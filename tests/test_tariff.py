"""Off-peak ranges and the splitting of an interval."""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from custom_components.plug_ledger.tariff import (
    RangeError,
    Tariff,
    format_ranges,
    is_off_peak,
    parse_ranges,
    split_interval,
)

PARIS = ZoneInfo("Europe/Paris")


def test_parse_and_format() -> None:
    ranges = parse_ranges(" 22h30-6h30 ; 12:00-14:00 ,")
    assert ranges == [(time(22, 30), time(6, 30)), (time(12), time(14))]
    assert format_ranges(ranges) == "22:30-06:30, 12:00-14:00"


@pytest.mark.parametrize("text", ["", "22:00", "25:00-06:00", "22:61-06:00", "08:00-08:00"])
def test_parse_errors(text: str) -> None:
    with pytest.raises(RangeError):
        parse_ranges(text)


def test_is_off_peak() -> None:
    ranges = parse_ranges("22:30-06:30, 12:00-14:00")
    assert is_off_peak(time(23), ranges)
    assert is_off_peak(time(3), ranges)
    assert is_off_peak(time(12, 30), ranges)
    assert not is_off_peak(time(6, 30), ranges)
    assert not is_off_peak(time(14), ranges)
    assert not is_off_peak(time(9), ranges)


def test_split_cuts_at_boundaries_and_midnight() -> None:
    ranges = parse_ranges("22:30-06:30")
    start = datetime(2026, 12, 13, 21, 30, tzinfo=PARIS)
    end = datetime(2026, 12, 14, 7, 30, tzinfo=PARIS)
    pieces = split_interval(start, end, ranges, PARIS)
    assert [(d.day, b, s / 3600) for d, b, s in pieces] == [
        (13, "hp", 1.0),
        (13, "hc", 1.5),
        (14, "hc", 6.5),
        (14, "hp", 1.0),
    ]


def test_split_without_ranges_and_dst() -> None:
    # Night of the change to winter time: 25 hours in the local day.
    start = datetime(2026, 10, 25, 0, 0, tzinfo=PARIS)
    end = datetime(2026, 10, 26, 0, 0, tzinfo=PARIS)
    pieces = split_interval(start, end, [], PARIS)
    assert len(pieces) == 1
    assert pieces[0][1] == "hp"
    assert pieces[0][2] == 25 * 3600


def test_tariff_from_options() -> None:
    base = Tariff.from_options({"tariff_type": "base", "price_base": 0.2})
    assert base.ranges == []
    assert base.cost(10, 5) == pytest.approx(3.0)
    hphc = Tariff.from_options(
        {"tariff_type": "hp_hc", "price_hp": 0.3, "price_hc": 0.1, "hc_ranges": "22:00-06:00"}
    )
    assert hphc.cost(10, 10) == pytest.approx(4.0)
