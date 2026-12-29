# Plug Ledger — notes for AI agents

- Domain `plug_ledger`, repository `systemedomotiqueresilient/ha-plug-ledger`. Name checked free on 2026-12-12 and 2026-12-13 (HACS default, HA core, GitHub; HACS domains not reachable from the sandbox: check again just before the catalog PR).
- Project card: Evernote notebook of the agents, note 25. Read it before any change. In the catalog since 2026-12-29 (hacs/default #16790 merged by frenck): the freeze is lifted.
- Rules (SDR): no third-party service, no new Python dependency, FR/EN texts (`translations/` only, no `strings.json`), `ruff check` clean, coverage ≥ 95 % (`.coveragerc`, admin_phone.py excluded), VERSION consistent with `manifest.json`, `const.py` and README, CHANGELOG and ROADMAP kept up to date, commits signed `systemedomotiqueresilient` with the GitHub noreply address. Never write user YAML.
- Minimum HA: 2026.3.
- Logging: never WARNING for normal situations (Bug Beacon turns WARNING+ into repairs).
- Design: the ledger stores **energy** per source and local day, `[peak, off-peak]`, never cost; cost = energy × tariff when read (dated tariffs in 0.2 will apply to the past). Split as it happens (`tariff.split_interval`, UTC arithmetic: same-zone local datetimes subtract as wall-clock times).
- Sensors are stored by entity registry id (`runtime.stable_id`, entity id only for a sensor without unique id) and resolved at start (`runtime.resolve`); a registry rename or removal reloads the entry; a sensor not found gives the repair `source_missing_<source id>`. Config entry 1.2 (migration from 1.1 in `__init__.py`). The ledger field `entity_id` holds that same stored id.
- Sources: the host (`entry.data`, mandatory) and subentries of type `source`. One service device per source; entities of a subentry carry `config_subentry_id`. The update listener reloads the entry on any change (options, data, subentries).
- Shared files copied unchanged from ha-sdr (main 4facc19): `admin_phone.py` 1.3.0, `tools/iqs_check.py` 1.1.0 (SHA-256 checked by tests/test_quality_scale.py), `tools/check_manifest.py`.
- Dev: `pip install -r requirements_test.txt pytest-cov && pytest --cov && ruff check . && ruff format --check .`
- Publication (Evernote notes 00 and 04): README with Marketplace then HACS sections inside `ha-marketplace:exclude` markers; manifest `categories` = energy.meters_monitoring (to validate by Mathieu); release tag = manifest version.
- Mathieu's local clones live under C:\Users\Mathieu\Documents\Gits.
- Review of the catalog PR (hacs/default #16790): never comment. After a change request AND after each merge of another PR, have Mathieu check on the PR page: (1) not a draft, (2) no conflict in "Merge info", (3) checks green. A documentation-only commit (no code, no manifest, no release) may go to main during the review.
- End of each version: site card `src/content/integrations/plug-ledger.md` in systemedomotiqueresilient/sdr-site; Plug Ledger row of `SUIVI.md` in systemedomotiqueresilient/sdr-suivi-integrations.
- Next allowed version: README.md (English) + README.fr.md from ha-sdr templates 1.0.0; hub_sdr 0.3.3 when the hub brick is added; keep CONTRIBUTING.md identical to ha-sdr templates (1.1.0, SHA-256 b3a2985a…cf394).
