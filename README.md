# Plug Ledger

🇬🇧 **English** · 🇫🇷 [Français](README.fr.md)

<!-- ha-marketplace:exclude-start -->
[![Validate](https://github.com/systemedomotiqueresilient/ha-plug-ledger/actions/workflows/validate.yml/badge.svg)](https://github.com/systemedomotiqueresilient/ha-plug-ledger/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/systemedomotiqueresilient/ha-plug-ledger)](https://github.com/systemedomotiqueresilient/ha-plug-ledger/releases)
<!-- ha-marketplace:exclude-end -->

**What does each device really cost you? Start with the heart of your home automation.**

Plug Ledger turns the energy measured by your smart plugs and metering modules into money, with your own contract: base or peak / off-peak, dated prices and your billing period. Everything stays local: no account, no cloud, no tariff downloaded.

- The machine running Home Assistant first, then any device with a cumulative energy sensor.
- Peak / off-peak split recorded as it happens, even for ranges starting at half past.
- Dated prices: a price change keeps the old prices for the past.

**Status:** In the Home Assistant Marketplace catalog.

📖 **Integration page** (in French): <https://www.systemedomotiqueresilient.fr/integrations/plug-ledger/>

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (Home Assistant 2026.11+)

*Settings → Marketplace* → search for **Plug Ledger** → Install.

### HACS (Home Assistant before 2026.11)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=systemedomotiqueresilient&repository=ha-plug-ledger&category=integration)

### Manual

Copy `custom_components/plug_ledger/` into `/config/custom_components/` and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

Requires Home Assistant 2026.3 or newer.

## Configuration

*Settings → Devices & services → Add integration → Plug Ledger*. Setup has four short screens:

1. **The Home Assistant host**: the energy sensor (kWh, Wh or MWh) of the plug or meter that powers the machine, a name for its device, and the admin phone. On a hypervisor (Proxmox…), it measures the whole machine, every virtual machine included.
2. **Contract**: base (single price) or peak / off-peak.
3. **Prices**: only those of the chosen contract, per kWh and taxes included, in the currency of Home Assistant; the off-peak ranges (`22:30-06:30`, `01:00-07:00, 12:00-14:00`, `22h30-6h30`); the subscription per month (optional).
4. **Billing period**: the reading date of your last bill, the next one it announces (approximate), and the meter index printed on it (optional).

Then:

- **Add measured device** (integration page): one per device, with its energy sensor and a name. A sensor that only gives watts: first create a kWh meter with the built-in *Integral* helper.
- **Options** (cog): a menu to change the prices or the contract, enter a new bill, or change the admin phone.
- **Reconfigure** (⋮ menu): change the host's energy sensor.

## Usage

### Sensors of each measured device

| Sensor | Value |
| --- | --- |
| Cost yesterday | Yesterday, midnight to midnight |
| Cost last 7 days | The 7 complete days before today |
| Cost this month | From the 1st to now |
| Cost current bill | From the last reading to now |
| Projected cost current bill | Measured cost + average daily cost × days without data and days left; `projected_annual_cost` as an attribute |

Attributes give the energy (`energy_kwh`, `energy_peak_kwh`, `energy_off_peak_kwh`), the period and `complete: false` when the period started before the first measurement.

### Contract device

- **Subscription current bill**: the subscription due since the last reading (monthly price × 12 / 365 per day). It belongs to the home, not to a device.
- **Billed energy last period**: once two bills have a meter index, the energy between them. `index_decreased: true` when an index went down (possible with plug-and-play solar panels on some meters); the value is then shown as it is.

## Prices and bills

### Changing the prices

*Options → Change the prices or the contract*: choose the contract, enter the prices, then say what kind of change it is.

- **Change**: the prices change from a date (today by default). The previous prices stay for the days before it.
- **Correction**: the prices of the current billing period were wrong. They are fixed from the start of the period; past periods keep their prices.

Each day is costed at its own prices. A change of the off-peak ranges applies to the energy measured from then on: the peak / off-peak split is recorded as it happens.

### Entering a bill

*Options → Enter a new bill*, or the repair that appears when the estimated reading date comes: the actual reading date printed on the bill closes the period; the bill also announces the next estimated date; the meter index is optional. Entering a bill with the same date again corrects it.

## How data is updated

- Every new value of a followed energy sensor adds the energy since the previous value. A dip of less than 10 % is ignored (noise); a larger drop is a meter reset.
- Sensors are followed by their entity registry id: renaming one changes nothing.
- When Home Assistant was stopped, the energy measured meanwhile is spread over the gap (400 days at most).
- At midnight the periods move and days older than 800 days are dropped.
- The ledger is saved in `.storage/plug_ledger.<entry id>` (part of Home Assistant backups).

## Troubleshooting

- **A cost stays unknown**: the energy sensor has not given a usable value yet (unavailable, or unit other than kWh, Wh or MWh).
- **The projected cost is unknown on the first day**: it needs one hour of measurement.
- **Repair "Energy sensor of … not found"**: the sensor was deleted or its integration is not loaded. Past days are kept; choose another sensor (*Reconfigure* for the host, or delete and add again the measured device).
- **A sensor without unique ID** (some YAML sensors) is followed by its entity ID: after renaming it, choose it again.
- Diagnostics (⋮ → *Download diagnostics*) give the configuration and the number of recorded days, no history.

## Known limitations

- Days recorded with a base contract have all their energy in "peak": a later correction to peak / off-peak prices costs them at the peak price.
- The comparison page (this month vs the same month last year, calendar year vs billing year) comes with the next version, in the Hub SDR.

## Admin phone

Plug Ledger sends its alerts to the administrator's phone, a setting shared by the SDR integrations: it is pre-filled from another SDR integration if one already has it, and can be changed in the options.

## Hub SDR

Plug Ledger does not have a panel yet. Its page in the Hub SDR comes with the next version.

## Removal

1. *Settings → Devices & services → Plug Ledger → ⋮ → Delete*.
2. Uninstall it: *Settings → Marketplace → Plug Ledger → ⋮ → Uninstall* (or HACS before 2026.11).
3. The ledger file and the repairs of the integration are deleted with it. Nothing is left behind.

## Development

```bash
pip install -r requirements_test.txt
pytest --cov
ruff check custom_components/ tests/
python tools/iqs_check.py custom_components/plug_ledger
```

## Contributing

Issues are welcome. Pull requests only after the maintainer's explicit approval in an issue: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
