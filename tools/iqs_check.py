"""Vérificateur du barème de qualité (quality_scale.yaml) des intégrations SDR.

IQS_CHECK_VERSION = "1.1.0"

Copié à l'identique dans tools/ de chaque intégration, comme check_manifest.py.
Toute évolution se fait dans ha-sdr (dossier quality_scale/).

Pourquoi : hassfest ne lit le fichier quality_scale.yaml que pour les
intégrations du cœur de Home Assistant. Pour une intégration personnalisée, il
l'ignore. Ce script applique donc :

1. toujours, sans dépendance : le format du cœur (toutes les règles présentes,
   statut done / todo / exempt, commentaire obligatoire pour exempt, aucune
   référence à une pull request), le niveau visé (aucune règle « todo » jusqu'au
   niveau visé ; argent par défaut, norme SDR), et des contrôles propres à la
   norme SDR pour certaines règles « done » ; enfin, toujours, l'alignement sur
   les règles de publication de HA (1.1.0) : pas de strings.json,
   translations/en.json présent, version minimale de HA de hacs.json au moins
   égale au plancher SDR (MIN_HA) ;
2. avec --core CHEMIN (dépôt home-assistant/core extrait) : en plus, les
   validateurs automatiques du cœur (config-flow, runtime-data,
   test-before-setup, unique-config-entry, discovery, reconfiguration-flow,
   strict-typing), sur le code de l'intégration.

Usage, depuis la racine du dépôt de l'intégration :

    python tools/iqs_check.py custom_components/<domaine> [--tier silver] [--core ../core]

Code de sortie 0 si tout est conforme, 1 sinon.
Liste des règles relevée dans home-assistant/core, commit 66952d4 (2026-11-30).
"""

from __future__ import annotations

import argparse
import ast
import configparser
import json
from pathlib import Path
import re
import sys
from typing import Any

IQS_CHECK_VERSION = "1.1.0"

TIERS = ("bronze", "silver", "gold", "platinum")

# Version minimale de HA commune aux intégrations SDR (décision de Mathieu, 2026-12-04) :
# 2026.3 jusqu'à HA 2027.4, puis 2026.11 ; à partir de HA 2027.11, 2026.12.
# Monter cette valeur (avec IQS_CHECK_VERSION) à chacune de ces étapes.
MIN_HA = "2026.3.0"

RULES: dict[str, list[str]] = {
    "bronze": [
        "action-setup",
        "appropriate-polling",
        "brands",
        "common-modules",
        "config-flow",
        "config-flow-test-coverage",
        "dependency-transparency",
        "docs-actions",
        "docs-conditions",
        "docs-high-level-description",
        "docs-installation-instructions",
        "docs-removal-instructions",
        "docs-triggers",
        "entity-event-setup",
        "entity-unique-id",
        "has-entity-name",
        "runtime-data",
        "test-before-configure",
        "test-before-setup",
        "unique-config-entry",
    ],
    "silver": [
        "action-exceptions",
        "config-entry-unloading",
        "docs-configuration-parameters",
        "docs-installation-parameters",
        "entity-unavailable",
        "integration-owner",
        "log-when-unavailable",
        "parallel-updates",
        "reauthentication-flow",
        "test-coverage",
    ],
    "gold": [
        "devices",
        "diagnostics",
        "discovery",
        "discovery-update-info",
        "docs-data-update",
        "docs-examples",
        "docs-known-limitations",
        "docs-supported-devices",
        "docs-supported-functions",
        "docs-troubleshooting",
        "docs-use-cases",
        "dynamic-devices",
        "entity-category",
        "entity-device-class",
        "entity-disabled-by-default",
        "entity-translations",
        "exception-translations",
        "icon-translations",
        "reconfiguration-flow",
        "repair-issues",
        "stale-devices",
    ],
    "platinum": ["async-dependency", "inject-websession", "strict-typing"],
}
ALL_RULES = [rule for tier in TIERS for rule in RULES[tier]]
RULE_TIER = {rule: tier for tier in TIERS for rule in RULES[tier]}

# Même expression que le cœur : un commentaire ne doit pas citer une pull request.
PULL_REQUEST_REFERENCE = re.compile(
    r"github\.com/[\w.-]+/[\w.-]+/pull/\d+"
    r"|[\w.-]+/[\w.-]+#\d+"
    r"|\bPR\s*#?\d+"
    r"|(?<![\w&/])#\d{3,}\b",
    re.IGNORECASE,
)
RULE_URL = "https://developers.home-assistant.io/docs/core/integration-quality-scale/rules/{rule}"

# Plateformes d'entités (noms de fichiers) : homeassistant.const.Platform de HA 2026.3.
PLATFORMS = {
    "ai_task", "air_quality", "alarm_control_panel", "assist_satellite", "binary_sensor",
    "button", "calendar", "camera", "climate", "conversation", "cover", "date",
    "datetime", "device_tracker", "event", "fan", "geo_location", "humidifier", "image",
    "image_processing", "lawn_mower", "light", "lock", "media_player",
    "notify", "number", "remote", "scene", "select", "sensor", "siren",
    "stt", "switch", "text", "time", "todo", "tts", "update", "vacuum", "valve",
    "wake_word", "water_heater", "weather",
}  # fmt: skip

MIN_COVERAGE = 95


def _load_yaml(path: Path) -> Any:
    try:
        import yaml  # PyYAML est fourni avec Home Assistant
    except ImportError:  # pragma: no cover
        sys.exit("PyYAML est nécessaire : pip install pyyaml (ou homeassistant).")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _status(value: Any) -> tuple[str | None, str | None]:
    """(statut, commentaire) d'une règle, ou (None, None) si le format est faux."""
    if isinstance(value, str):
        return value, None
    if isinstance(value, dict) and set(value) <= {"status", "comment"}:
        status, comment = value.get("status"), value.get("comment")
        if isinstance(status, str) and (comment is None or isinstance(comment, str)):
            return status, comment
    return None, None


def check_file(data: Any) -> tuple[list[str], dict[str, str]]:
    """Format du fichier. Renvoie (erreurs, statut de chaque règle)."""
    errors: list[str] = []
    statuses: dict[str, str] = {}
    if not isinstance(data, dict) or not isinstance(data.get("rules"), dict):
        return ["Le fichier doit contenir une clé « rules » (dictionnaire)."], statuses
    if set(data) != {"rules"}:
        errors.append(f"Clés inattendues : {sorted(set(data) - {'rules'})}.")
    rules = data["rules"]
    for name in sorted(set(rules) - set(ALL_RULES)):
        errors.append(f"[{name}] Règle inconnue (absente du barème du cœur).")
    for name in ALL_RULES:
        if name not in rules:
            errors.append(f"[{name}] Règle absente : le cœur exige toutes les règles.")
            continue
        status, comment = _status(rules[name])
        if status not in {"done", "todo", "exempt"}:
            errors.append(f"[{name}] Statut invalide : done, todo, ou {{status, comment}}.")
            continue
        if status == "exempt" and not (comment and comment.strip()):
            errors.append(f"[{name}] « exempt » exige un commentaire qui justifie l'exemption.")
        if isinstance(rules[name], dict) and comment is None:
            errors.append(f"[{name}] La forme développée exige un commentaire.")
        if comment and (match := PULL_REQUEST_REFERENCE.search(comment)):
            errors.append(
                f"[{name}] Le commentaire cite une pull request ({match.group(0)}) : "
                "décrire ce qui manque ou pourquoi la règle est exemptée."
            )
        statuses[name] = status
    return errors, statuses


def check_tier(statuses: dict[str, str], tier: str) -> list[str]:
    """Aucune règle « todo » jusqu'au niveau visé (bronze et argent au minimum)."""
    errors: list[str] = []
    upto = TIERS[: max(TIERS.index(tier), TIERS.index("silver")) + 1]
    for level in upto:
        missing = [r for r in RULES[level] if statuses.get(r) not in {"done", "exempt"}]
        if missing:
            listed = "\n".join(f"  {rule}: todo" for rule in missing)
            errors.append(f"Niveau {level} incomplet (norme SDR : aucun todo) :\n{listed}")
    return errors


def _module(path: Path) -> ast.Module | None:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None


def _defines(module: ast.Module, name: str) -> bool:
    for node in module.body:
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            return True
    return False


def _repo_root(integration: Path) -> Path:
    """Racine du dépôt : le dossier qui contient custom_components/."""
    for parent in integration.resolve().parents:
        if parent.name == "custom_components":
            return parent.parent
    return integration.resolve().parent


def check_sdr(integration: Path, statuses: dict[str, str]) -> list[str]:
    """Contrôles de la norme SDR sur les règles marquées « done »."""
    errors: list[str] = []
    done = {rule for rule, status in statuses.items() if status == "done"}
    root = _repo_root(integration)
    try:
        manifest = json.loads((integration / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["manifest.json absent ou illisible."]

    if "parallel-updates" in done:
        for file in sorted(integration.glob("*.py")):
            module = _module(file) if file.stem in PLATFORMS else None
            if module is not None and not _defines(module, "PARALLEL_UPDATES"):
                errors.append(
                    f"[parallel-updates] {file.name} : PARALLEL_UPDATES absent "
                    "(obligatoire dans chaque plateforme)."
                )

    if "docs-removal-instructions" in done:
        readme = root / "README.md"
        text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
        if not re.search(r"^#{1,6}\s.*\b(removal|uninstall)", text, re.IGNORECASE | re.MULTILINE):
            errors.append("[docs-removal-instructions] README.md : section « Removal » absente.")

    if "integration-owner" in done and not manifest.get("codeowners"):
        errors.append("[integration-owner] codeowners est vide dans manifest.json.")

    if "config-flow" in done and not (
        manifest.get("config_flow") and (integration / "config_flow.py").is_file()
    ):
        errors.append("[config-flow] config_flow: true et config_flow.py sont attendus.")

    if "test-coverage" in done:
        errors.extend(_check_coverage(root))

    errors.extend(check_publication(integration))
    return errors


def _version(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", value)[:3])


def check_publication(integration: Path) -> list[str]:
    """Règles de publication de HA, suivies par la norme SDR (1.1.0)."""
    errors: list[str] = []
    if (integration / "strings.json").exists():
        errors.append(
            "[publication] strings.json : à supprimer, une intégration personnalisée "
            "livre des traductions complètes dans translations/ (guide du Marketplace)."
        )
    if not (integration / "translations" / "en.json").is_file():
        errors.append("[publication] translations/en.json complet attendu.")
    hacs = _repo_root(integration) / "hacs.json"
    if hacs.is_file():
        try:
            minimum = str(json.loads(hacs.read_text(encoding="utf-8")).get("homeassistant") or "")
        except ValueError:
            return [*errors, "[publication] hacs.json illisible."]
        if not minimum:
            errors.append(
                f"[publication] hacs.json : clé homeassistant absente (plancher {MIN_HA})."
            )
        elif _version(minimum) < _version(MIN_HA):
            errors.append(
                f"[publication] hacs.json : homeassistant = {minimum}, "
                f"le plancher SDR est {MIN_HA}."
            )
    return errors


def _check_coverage(root: Path) -> list[str]:
    """Seuil de couverture de 95 % au moins, dans .coveragerc ou pyproject.toml."""
    threshold: float | None = None
    rc = root / ".coveragerc"
    if rc.is_file():
        parser = configparser.ConfigParser()
        parser.read(rc, encoding="utf-8")
        if parser.has_option("report", "fail_under"):
            threshold = parser.getfloat("report", "fail_under")
    pyproject = root / "pyproject.toml"
    if threshold is None and pyproject.is_file():
        match = re.search(
            r"^\s*fail_under\s*=\s*([0-9.]+)", pyproject.read_text(encoding="utf-8"), re.MULTILINE
        )
        if match:
            threshold = float(match.group(1))
    if threshold is None:
        return ["[test-coverage] Aucun fail_under (.coveragerc ou pyproject.toml)."]
    if threshold < MIN_COVERAGE:
        return [f"[test-coverage] fail_under = {threshold:g} : la norme SDR exige {MIN_COVERAGE}."]
    return []


def check_core(integration: Path, statuses: dict[str, str], core: Path) -> list[str]:
    """Validateurs automatiques du cœur, à partir d'une copie de home-assistant/core."""
    # Deux organisations du dépôt du cœur : jusqu'en 2026.x, tout est dans
    # script/hassfest ; ensuite, le modèle passe dans le paquet packages/hassfest.
    # Prendre de préférence le tag du cœur qui correspond à la version de HA
    # installée pour les tests (même version de Python et de homeassistant).
    for extra in (core / "packages" / "hassfest", core):
        if extra.is_dir() and str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    try:
        from script.hassfest import quality_scale as core_iqs

        if (core / "packages" / "hassfest").is_dir():
            from hassfest.model import Config, Integration
        else:
            from script.hassfest.model import Config, Integration
    except Exception as err:  # noqa: BLE001  (dépend de la copie du cœur)
        return [
            f"Validateurs du cœur indisponibles depuis {core} ({type(err).__name__}: {err}). "
            "Il faut une copie de home-assistant/core, avec probatio et homeassistant installés."
        ]
    config = Config(
        specific_integrations=[integration.resolve()],
        root=core.resolve(),
        action="validate",
        requirements=False,
    )
    model = Integration(integration.resolve(), config)
    model.load_manifest()
    done = {rule for rule, status in statuses.items() if status == "done"}
    errors: list[str] = []
    for rule in sorted(done):
        validator = core_iqs.VALIDATORS.get(rule)
        if validator is None:
            continue
        try:
            found = validator.validate(config, model, rules_done=done)
        except Exception as err:  # noqa: BLE001
            errors.append(f"[{rule}] Validateur du cœur en échec : {type(err).__name__}: {err}")
            continue
        errors.extend(
            f"[{rule}] {message} ({RULE_URL.format(rule=rule)})" for message in found or []
        )
    return errors


def run(integration: Path, tier: str = "silver", core: Path | None = None) -> list[str]:
    path = integration / "quality_scale.yaml"
    if not path.is_file():
        return [f"{path} introuvable."]
    try:
        data = _load_yaml(path)
    except Exception as err:  # noqa: BLE001
        return [f"quality_scale.yaml illisible : {err}"]
    errors, statuses = check_file(data)
    errors += check_tier(statuses, tier)
    errors += check_sdr(integration, statuses)
    if core is not None:
        errors += check_core(integration, statuses, core)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("integration", type=Path, help="custom_components/<domaine>")
    parser.add_argument("--tier", choices=TIERS, default="silver")
    parser.add_argument("--core", type=Path, help="copie de home-assistant/core (facultatif)")
    args = parser.parse_args(argv)
    errors = run(args.integration, args.tier, args.core)
    if errors:
        print(f"Barème de qualité : {len(errors)} problème(s).")
        for error in errors:
            print(f"- {error}")
        return 1
    mode = " (avec les validateurs du cœur)" if args.core else ""
    print(f"Barème de qualité conforme au niveau {args.tier}{mode}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
