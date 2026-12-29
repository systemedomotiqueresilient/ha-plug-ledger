"""Bills: the actual reading date that closes a period, and the meter index.

Pure functions on the config entry options.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from .const import (
    CONF_BILLS,
    CONF_INDEX_HC,
    CONF_INDEX_HP,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_READING_DATE,
)


def bill_entry(reading: date, index_hp: float | None, index_hc: float | None) -> dict[str, Any]:
    """A bill as stored: its reading date and, if known, the meter index."""
    entry: dict[str, Any] = {CONF_READING_DATE: reading.isoformat()}
    if index_hp is not None:
        entry[CONF_INDEX_HP] = float(index_hp)
    if index_hc is not None:
        entry[CONF_INDEX_HC] = float(index_hc)
    return entry


def apply_bill(
    options: Mapping[str, Any],
    *,
    reading: date,
    following: date,
    index_hp: float | None,
    index_hc: float | None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """New options after a bill, and errors per field.

    The actual reading date becomes the start of the current period; the date the
    bill announces becomes the estimated next reading. A bill with the same date
    as the last one replaces it (correction of an entry).
    """
    errors: dict[str, str] = {}
    current = date.fromisoformat(options[CONF_LAST_READING])
    if reading < current:
        errors[CONF_READING_DATE] = "before_last"
    if following <= reading:
        errors[CONF_NEXT_READING] = "next_before_last"
    if errors:
        return dict(options), errors
    bills = [b for b in options.get(CONF_BILLS, []) if b[CONF_READING_DATE] != reading.isoformat()]
    bills.append(bill_entry(reading, index_hp, index_hc))
    bills.sort(key=lambda b: b[CONF_READING_DATE])
    new = dict(options)
    new[CONF_BILLS] = bills
    new[CONF_LAST_READING] = reading.isoformat()
    new[CONF_NEXT_READING] = following.isoformat()
    return new, errors


def billed_energy(bills: list[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Energy between the last two bills that both have an index, or None.

    An index lower than the previous one is accepted: with some meters,
    plug-and-play solar panels make the consumption index go back.
    """
    indexed = [b for b in bills if CONF_INDEX_HP in b]
    if len(indexed) < 2:
        return None
    before, after = indexed[-2], indexed[-1]
    peak = after[CONF_INDEX_HP] - before[CONF_INDEX_HP]
    off_peak = None
    if CONF_INDEX_HC in before and CONF_INDEX_HC in after:
        off_peak = after[CONF_INDEX_HC] - before[CONF_INDEX_HC]
    total = peak + (off_peak or 0.0)
    return {
        "energy_kwh": round(total, 3),
        "period_start": before[CONF_READING_DATE],
        "period_end": after[CONF_READING_DATE],
        "energy_peak_kwh": round(peak, 3),
        "energy_off_peak_kwh": None if off_peak is None else round(off_peak, 3),
        "index_decreased": peak < 0 or (off_peak is not None and off_peak < 0),
    }
