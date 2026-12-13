"""Tariff helpers: off-peak ranges, splitting of an interval, prices.

Pure functions, no Home Assistant state: easy to test.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import re
from typing import Any

from .const import (
    BUCKET_HC,
    BUCKET_HP,
    CONF_HC_RANGES,
    CONF_PRICE_BASE,
    CONF_PRICE_HC,
    CONF_PRICE_HP,
    CONF_TARIFF_TYPE,
    TARIFF_HPHC,
)

_RANGE_RE = re.compile(r"^\s*(\d{1,2})[:h](\d{2})\s*-\s*(\d{1,2})[:h](\d{2})\s*$")

type Range = tuple[time, time]


class RangeError(ValueError):
    """Off-peak ranges that cannot be read."""


def _to_time(hours: str, minutes: str) -> time:
    h, m = int(hours), int(minutes)
    if h > 23 or m > 59:
        raise RangeError(f"{hours}:{minutes}")
    return time(h, m)


def parse_ranges(text: str) -> list[Range]:
    """Read "22:30-06:30, 12:00-14:00" (also "22h30-6h30", ";" as separator)."""
    ranges: list[Range] = []
    for part in re.split(r"[,;]", text or ""):
        if not part.strip():
            continue
        match = _RANGE_RE.match(part)
        if match is None:
            raise RangeError(part.strip())
        start = _to_time(match[1], match[2])
        end = _to_time(match[3], match[4])
        if start == end:
            raise RangeError(part.strip())
        ranges.append((start, end))
    if not ranges:
        raise RangeError("empty")
    return ranges


def format_ranges(ranges: list[Range]) -> str:
    """Canonical text form, stored in the options."""
    return ", ".join(f"{s:%H:%M}-{e:%H:%M}" for s, e in ranges)


def is_off_peak(moment: time, ranges: list[Range]) -> bool:
    """True when the local time of day is inside an off-peak range."""
    for start, end in ranges:
        if start < end:
            if start <= moment < end:
                return True
        elif moment >= start or moment < end:
            return True
    return False


def split_interval(
    start: datetime, end: datetime, ranges: list[Range], tz: tzinfo
) -> list[tuple[date, str, float]]:
    """Cut [start, end) at midnights and at the off-peak boundaries.

    Returns (local day, bucket, seconds). With no range, everything is "hp"
    (the single price of a base contract).
    """
    # Arithmetic and comparisons in UTC: same-zone local datetimes subtract as
    # wall-clock times, which is wrong on daylight saving days.
    cursor = start.astimezone(UTC)
    end = end.astimezone(UTC)
    pieces: list[tuple[date, str, float]] = []
    while cursor < end:
        local = cursor.astimezone(tz)
        day = local.date()
        candidates = [datetime.combine(day + timedelta(days=1), time(0), tzinfo=tz)]
        for r_start, r_end in ranges:
            candidates.append(datetime.combine(day, r_start, tzinfo=tz))
            candidates.append(datetime.combine(day, r_end, tzinfo=tz))
        after = [c.astimezone(UTC) for c in candidates]
        seg_end = min([c for c in after if c > cursor] + [end])
        middle = (cursor + (seg_end - cursor) / 2).astimezone(tz)
        bucket = BUCKET_HC if ranges and is_off_peak(middle.time(), ranges) else BUCKET_HP
        pieces.append((day, bucket, (seg_end - cursor).total_seconds()))
        cursor = seg_end
    return pieces


@dataclass(frozen=True)
class Tariff:
    """Prices of the contract (per kWh) and off-peak ranges."""

    price_hp: float
    price_hc: float
    ranges: list[Range]

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Tariff:
        """Build from the config entry options."""
        if options.get(CONF_TARIFF_TYPE) == TARIFF_HPHC:
            return cls(
                price_hp=float(options[CONF_PRICE_HP]),
                price_hc=float(options[CONF_PRICE_HC]),
                ranges=parse_ranges(options[CONF_HC_RANGES]),
            )
        price = float(options[CONF_PRICE_BASE])
        return cls(price_hp=price, price_hc=price, ranges=[])

    def cost(self, hp_kwh: float, hc_kwh: float) -> float:
        """Cost of an energy split."""
        return hp_kwh * self.price_hp + hc_kwh * self.price_hc
