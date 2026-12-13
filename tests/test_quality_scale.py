"""Barème de qualité de Home Assistant, norme SDR (modèle commun de ha-sdr/quality_scale).

Copier en tests/test_quality_scale.py, remplacer plug_ledger, et copier
quality_scale/iqs_check.py de ha-sdr dans tools/ sans le modifier.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "plug_ledger"

# Empreinte publiée dans ha-sdr (CHANGELOG_quality_scale.md) pour la version copiée.
IQS_CHECK_VERSION = "1.1.0"
IQS_CHECK_SHA256 = "f4039d561eb45567d8b57dc568438434aa3bf8f680ea65c1f4b83b4cdf904376"

sys.path.insert(0, str(ROOT / "tools"))
import iqs_check  # noqa: E402


def test_iqs_check_copied_unchanged() -> None:
    path = ROOT / "tools" / "iqs_check.py"
    assert iqs_check.IQS_CHECK_VERSION == IQS_CHECK_VERSION
    assert hashlib.sha256(path.read_bytes()).hexdigest() == IQS_CHECK_SHA256


def test_quality_scale_silver() -> None:
    """Aucun todo en bronze ni en argent, format du cœur, contrôles SDR."""
    errors = iqs_check.run(ROOT / "custom_components" / DOMAIN, tier="silver")
    assert errors == [], "\n".join(errors)


def test_manifest_conforms() -> None:
    """Shared manifest check of ha-sdr (check_manifest.py, copied unchanged)."""
    import check_manifest  # noqa: PLC0415

    manifest = ROOT / "custom_components" / DOMAIN / "manifest.json"
    assert check_manifest.main(["check_manifest.py", str(manifest), str(ROOT / "VERSION")]) == 0


ADMIN_PHONE_SHA256 = "38f74609b319ceb0c56395ff13454d8bbdc72246b1dc02bcf6ad4babf768ddf8"


def test_admin_phone_copied_unchanged() -> None:
    """admin_phone.py 1.3.0 copied unchanged from ha-sdr."""
    path = ROOT / "custom_components" / DOMAIN / "admin_phone.py"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ADMIN_PHONE_SHA256
