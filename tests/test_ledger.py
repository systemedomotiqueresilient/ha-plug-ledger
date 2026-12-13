"""The ledger: deltas, resets, dips, gaps, retention, storage."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.plug_ledger.ledger import Ledger
from custom_components.plug_ledger.tariff import parse_ranges

PARIS = ZoneInfo("Europe/Paris")
RANGES = parse_ranges("22:00-06:00")


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=PARIS)


def _record(ledger: Ledger, value: float, moment: datetime, source: str = "host") -> bool:
    return ledger.record(
        source, entity_id="sensor.e", value_kwh=value, moment=moment, ranges=RANGES, tz=PARIS
    )


async def test_split_between_peak_and_off_peak(hass) -> None:
    ledger = Ledger(hass, "entry")
    assert not _record(ledger, 10.0, _at(13, 21))
    assert _record(ledger, 12.0, _at(13, 23))  # 1 h peak, 1 h off-peak
    hp, hc = ledger.energy("host", date(2026, 12, 13), date(2026, 12, 13))
    assert hp == pytest.approx(1.0)
    assert hc == pytest.approx(1.0)
    assert ledger.data_since("host") == date(2026, 12, 13)


async def test_dip_reset_and_out_of_order(hass) -> None:
    ledger = Ledger(hass, "entry")
    _record(ledger, 100.0, _at(13, 10))
    assert not _record(ledger, 99.5, _at(13, 11))  # small dip: ignored
    assert _record(ledger, 101.0, _at(13, 12))
    assert _record(ledger, 2.0, _at(13, 13))  # reset: 2 kWh since zero
    assert _record(ledger, 3.0, _at(13, 13))  # same timestamp: still counted
    assert not _record(ledger, 3.0, _at(13, 14))  # no energy
    hp, hc = ledger.energy("host", date(2026, 12, 13), date(2026, 12, 13))
    assert hp + hc == pytest.approx(4.0)


async def test_new_meter_and_unknown_source(hass) -> None:
    ledger = Ledger(hass, "entry")
    _record(ledger, 50.0, _at(13, 10))
    assert not ledger.record(
        "host", entity_id="sensor.other", value_kwh=7.0, moment=_at(13, 11), ranges=[], tz=PARIS
    )
    assert ledger.energy("missing", date(2026, 12, 1), date(2026, 12, 31)) == (0.0, 0.0)
    assert ledger.energy("host", date(2026, 12, 31), date(2026, 12, 1)) == (0.0, 0.0)
    assert ledger.data_since("missing") is None
    assert ledger.data_since("host") == date(2026, 12, 13)  # first value, no day yet


async def test_long_gap_is_cut_and_prune(hass) -> None:
    ledger = Ledger(hass, "entry")
    old = _at(13, 12) - timedelta(days=900)
    _record(ledger, 0.0, old)
    _record(ledger, 1000.0, _at(13, 12))
    first = ledger.data_since("host")
    assert first == date(2026, 12, 13) - timedelta(days=400)
    ledger.prune(date(2026, 12, 13) + timedelta(days=500))
    assert ledger.data_since("host") > first
    ledger.keep_only(set())
    assert ledger.sources == {}


async def test_save_and_load(hass, hass_storage) -> None:
    ledger = Ledger(hass, "entry")
    _record(ledger, 1.0, _at(13, 10))
    _record(ledger, 2.0, _at(13, 11))
    ledger.notified_reading = "2027-09-18"
    await ledger.async_save_now()
    again = Ledger(hass, "entry")
    await again.async_load()
    assert again.energy("host", date(2026, 12, 13), date(2026, 12, 13))[0] == pytest.approx(1.0)
    assert again.notified_reading == "2027-09-18"
    await again.async_remove()
    assert "plug_ledger.entry" not in hass_storage
