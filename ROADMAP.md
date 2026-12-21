# Roadmap

Ideas validated by Mathieu (project card in the agents' Evernote notebook, note 25). Nothing is developed before the integration is in the catalog.

## 0.2
- **Contract screens split** (Mathieu, 2026-12-13): first choose *Base* or *Peak / off-peak*, then a second screen with only the fields of that contract (base price; or peak and off-peak prices with the ranges). Same in the options flow.
- **Dated tariffs**: at each price change, ask *correction* (applies to the current billing period only) or *change* (new price from a date; previous prices kept for previous periods).
- **Bill entry**: actual reading date that freezes the period (days moved between periods are recalculated), next estimated date, optional **meter index** (gap between measured devices, Linky and billed energy; an index going down is accepted with an explanation, e.g. plug-and-play solar).
- **Card**: yesterday, last 7 days, this month, last month, this year, last year, this month vs the same month last year; toggle *calendar year* / *current bill*; the host shown first.
- Subscription (standing charge) shown apart, at household level.
- Hub SDR brick; admin phone in the hub.

## Later
- Linky (TIC module, e.g. ZLinky): actual tariff period instead of the ranges, total of the home to compare with the sum of the devices.
- Tempo / EJP: tariff model with N periods.
- **Replacement simulation of the host**: built-in catalog of Nabu Casa hardware (consumption from the official datasheets; *production* and *software support* statuses, e.g. Yellow: production ended, still supported) or custom entry; price entered by the user; payback time from the measured consumption.
- Device Passport complements (no dependency): cost of use on the device's passport; a *wish* with price and announced consumption feeds the replacement simulation; a power-hungry device can be marked *to replace* by the user.
