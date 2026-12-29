"""0.2.0: dated tariffs (correction / modification), subscription, bills and index."""

from __future__ import annotations

from datetime import date

from homeassistant.core import HomeAssistant
import pytest

from custom_components.plug_ledger.billing import apply_bill, billed_energy
from custom_components.plug_ledger.tariff import TariffSchedule, apply_change

BASE = {"tariff_type": "base", "price_base": 0.20, "subscription": 12.0}
NEW = {"tariff_type": "base", "price_base": 0.30, "subscription": 18.0}
PERIOD = date(2026, 9, 21)


def _first() -> list[dict]:
    return [{"from": "", **BASE}]


def test_modification_from_a_date() -> None:
    tariffs = apply_change(
        _first(), NEW, "modification", effect=date(2027, 2, 1), period_start=PERIOD
    )
    assert [t["from"] for t in tariffs] == ["", "2027-02-01"]
    # A second modification before the first one replaces it.
    again = apply_change(
        tariffs, BASE, "modification", effect=date(2027, 1, 1), period_start=PERIOD
    )
    assert [t["from"] for t in again] == ["", "2027-01-01"]
    # Without a date, the change starts with the billing period.
    no_date = apply_change(_first(), NEW, "modification", effect=None, period_start=PERIOD)
    assert [t["from"] for t in no_date] == ["", "2026-09-21"]


def test_modification_before_everything_replaces_all() -> None:
    tariffs = [{"from": "", **BASE}, {"from": "2026-10-01", **NEW}]
    replaced = apply_change(
        tariffs, NEW, "modification", effect=date(2020, 1, 1), period_start=PERIOD
    )
    assert len(replaced) == 2
    replaced = apply_change(
        [{"from": "2026-10-01", **BASE}],
        NEW,
        "modification",
        effect=date(2020, 1, 1),
        period_start=PERIOD,
    )
    assert [t["from"] for t in replaced] == [""]


def test_correction() -> None:
    # Tariff in force started before the period: the past keeps it.
    split = apply_change(_first(), NEW, "correction", effect=None, period_start=PERIOD)
    assert [t["from"] for t in split] == ["", "2026-09-21"]
    # Tariff in force started within the period: replaced where it stands.
    tariffs = [{"from": "", **BASE}, {"from": "2026-11-01", **BASE}]
    fixed = apply_change(tariffs, NEW, "correction", effect=None, period_start=PERIOD)
    assert [t["from"] for t in fixed] == ["", "2026-11-01"]
    assert fixed[1]["price_base"] == 0.30


def test_schedule_costs_each_day_at_its_prices() -> None:
    schedule = TariffSchedule([{"from": "", **BASE}, {"from": "2026-12-10", **NEW}])
    days = [(date(2026, 12, 9), 1.0, 0.0), (date(2026, 12, 10), 1.0, 0.0)]
    assert schedule.cost(days) == pytest.approx(0.50)
    assert schedule.subscription(date(2026, 12, 9), date(2026, 12, 10)) == pytest.approx(
        (12 + 18) * 12 / 365
    )
    assert schedule.entry_at(date(2000, 1, 1)).subscription == 12.0
    with pytest.raises(ValueError):
        TariffSchedule([])


def test_apply_bill() -> None:
    options = {"last_reading": "2026-09-21", "next_reading": "2027-09-18", "bills": []}
    new, errors = apply_bill(
        options, reading=date(2027, 9, 21), following=date(2028, 9, 20), index_hp=100, index_hc=None
    )
    assert errors == {}
    assert new["last_reading"] == "2027-09-21"
    assert new["bills"] == [{"reading_date": "2027-09-21", "index_hp": 100.0}]
    # Same date again: a correction of that bill, not a second one.
    again, _ = apply_bill(
        new, reading=date(2027, 9, 21), following=date(2028, 9, 20), index_hp=110, index_hc=None
    )
    assert again["bills"] == [{"reading_date": "2027-09-21", "index_hp": 110.0}]
    _, errors = apply_bill(
        options, reading=date(2026, 1, 1), following=date(2025, 1, 1), index_hp=None, index_hc=None
    )
    assert errors == {"reading_date": "before_last", "next_reading": "next_before_last"}


def test_billed_energy() -> None:
    assert billed_energy([{"reading_date": "2026-09-21", "index_hp": 1.0}]) is None
    result = billed_energy(
        [
            {"reading_date": "2025-09-20"},
            {"reading_date": "2026-09-21", "index_hp": 1000.0, "index_hc": 500.0},
            {"reading_date": "2027-09-21", "index_hp": 3000.0, "index_hc": 400.0},
        ]
    )
    assert result == {
        "energy_kwh": 1900.0,
        "period_start": "2026-09-21",
        "period_end": "2027-09-21",
        "energy_peak_kwh": 2000.0,
        "energy_off_peak_kwh": -100.0,
        "index_decreased": True,
    }
    base = billed_energy(
        [
            {"reading_date": "2026-09-21", "index_hp": 1000.0},
            {"reading_date": "2027-09-21", "index_hp": 3500.0, "index_hc": 10.0},
        ]
    )
    assert base["energy_kwh"] == 2500.0
    assert base["energy_off_peak_kwh"] is None
    assert base["index_decreased"] is False


async def test_contract_sensors(hass: HomeAssistant, europe, config_entry) -> None:
    from .conftest import ENERGY, HOST  # noqa: PLC0415

    hass.states.async_set(HOST, "100", ENERGY)
    options = dict(config_entry.options)
    options["bills"] = [
        {"reading_date": "2025-09-20", "index_hp": 10000.0},
        {"reading_date": "2026-09-21", "index_hp": 13900.0},
    ]
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options=options)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    billed = hass.states.get("sensor.contract_billed_energy_last_period")
    assert float(billed.state) == 3900.0
    assert billed.attributes["index_decreased"] is False
    subscription = hass.states.get("sensor.contract_subscription_current_bill")
    assert float(subscription.state) > 0
    assert subscription.attributes["monthly_subscription"] == 15.0
    assert subscription.attributes["period_start"] == "2026-09-21"
    # Midnight signal: the subscription is written again.
    from homeassistant.helpers.dispatcher import async_dispatcher_send  # noqa: PLC0415

    async_dispatcher_send(hass, config_entry.runtime_data.signal("contract"))
    await hass.async_block_till_done()


async def test_no_billed_energy_without_two_indexes(hass: HomeAssistant, loaded_entry) -> None:
    billed = hass.states.get("sensor.contract_billed_energy_last_period")
    assert billed.state == "unknown"
    assert "period_start" not in billed.attributes
