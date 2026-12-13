# Changelog

## 0.1.0 — 2026-12-13

First version, for the catalog request.

- The Home Assistant host as mandatory measured device (its energy sensor), then any number of measured devices as subentries (smart plugs, pilot wire modules with metering, DIN rail meters…).
- Contract: base, or peak / off-peak with free off-peak ranges (half hours, two ranges a day).
- Ledger of energy per device and per local day, split peak / off-peak as it happens (in proportion to time, cut at midnight and at the range boundaries, daylight saving days included); meter resets and small dips handled; gaps spread (400 days at most); 800 days kept.
- Five cost sensors per device: yesterday, last 7 days, this month, current bill, projected cost of the current bill (with the projected yearly cost).
- Billing period from the last reading to the estimated next one; repair to enter the actual reading date when it comes; one reminder to the admin phone.
- Admin phone convention: `admin_phone.py` 1.3.0 copied unchanged from ha-sdr (SHA-256 `38f74609…8ddf8`).
- Options flow, reconfigure flow (host sensor), diagnostics without history, FR/EN, icons.
- Quality scale (54 rules, silver) checked by ha-sdr's `iqs_check.py` 1.1.0; manifest checked by `check_manifest.py`; coverage ≥ 95 %.
