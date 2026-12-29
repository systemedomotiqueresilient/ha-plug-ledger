# Changelog

## 0.2.0 — 2026-12-30

- **Contract screens split**: the contract type first, then only the prices of that contract (base price, or peak and off-peak prices with the ranges). Same in the options.
- **Dated tariffs**: a price change asks *Change* (new prices from a date, the previous prices stay for the days before) or *Correction* (prices of the current billing period fixed from its start; past periods keep theirs). Each day is costed at its own prices.
- **Subscription** per month (optional), dated with the prices; new *Contract* device with **Subscription current bill**.
- **Bills**: options menu *Enter a new bill* (actual reading date that closes the period, next estimated date, optional meter index, base / peak and off-peak); the reading date repair asks the same. A bill with the same date corrects it. **Billed energy last period** from the index of the last two bills; an index going down is accepted (`index_decreased`).
- Options become a menu: prices or contract, new bill, admin phone.
- Migration of the config entry 1.2 → 1.3: current prices become the first dated tariff, the last reading the first bill.
- README in English (`README.md`) and French (`README.fr.md`), from the ha-sdr templates 1.0.0.

## 0.1.1 — 2026-12-29

Point raised by the catalog review (hacs/default #16790, frenck).

- Followed energy sensors are now stored by their **entity registry id**: renaming a sensor in Home Assistant no longer stops its costs. A rename is followed at once (the entry reloads) and the last meter value is kept, so no energy is lost.
- Migration of existing entries (config entry 1.1 → 1.2): host and measured devices converted to registry ids; the ledger keeps its baseline. Sensors without unique ID stay followed by entity id.
- New repair, one per device, when its energy sensor cannot be found (deleted, or integration not loaded); it goes away when the sensor is back or replaced. Removed with the integration.
- Diagnostics tell whether each source is followed by registry id.
- README: troubleshooting for renamed and missing sensors (EN/FR).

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
