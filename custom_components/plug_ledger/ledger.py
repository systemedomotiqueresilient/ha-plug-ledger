"""The ledger: energy per source, per local day, split peak / off-peak.

Kept in .storage/plug_ledger.<entry_id> (part of the Home Assistant backups).
Energy is stored, never cost: the cost is computed with the tariff when read,
so that dated tariffs apply to the past: each day at its own prices.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    BUCKET_HP,
    DOMAIN,
    MAX_GAP_DAYS,
    RESET_TOLERANCE,
    RETENTION_DAYS,
)
from .tariff import Range, split_interval

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 60


class Ledger:
    """Daily energy of every source, with the last meter value seen."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prepare the store."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True
        )
        self.sources: dict[str, dict[str, Any]] = {}
        self.notified_reading: str | None = None

    async def async_load(self) -> None:
        """Load the saved data."""
        data = await self._store.async_load() or {}
        self.sources = data.get("sources", {})
        self.notified_reading = data.get("notified_reading")

    def _data(self) -> dict[str, Any]:
        return {"sources": self.sources, "notified_reading": self.notified_reading}

    def schedule_save(self) -> None:
        """Save a little later (many small updates)."""
        self._store.async_delay_save(self._data, SAVE_DELAY)

    async def async_save_now(self) -> None:
        """Save immediately (unload, stop)."""
        await self._store.async_save(self._data())

    async def async_remove(self) -> None:
        """Delete the file (integration removed)."""
        await self._store.async_remove()

    def rename_meter(self, source_id: str, old: str, new: str) -> None:
        """Same meter under a new identifier: keep its last value (no lost delta)."""
        src = self.sources.get(source_id)
        if src is not None and old != new and src["entity_id"] == old:
            src["entity_id"] = new
            self.schedule_save()

    def keep_only(self, source_ids: set[str]) -> None:
        """Forget sources that are no longer configured."""
        for source_id in set(self.sources) - source_ids:
            del self.sources[source_id]

    def record(
        self,
        source_id: str,
        *,
        entity_id: str,
        value_kwh: float,
        moment: datetime,
        ranges: list[Range],
        tz: tzinfo,
    ) -> bool:
        """Add the energy measured since the previous value. True if something was added."""
        src = self.sources.setdefault(
            source_id, {"entity_id": entity_id, "last_value": None, "last_ts": None, "days": {}}
        )
        if src["entity_id"] != entity_id:
            # Another meter for the same source: no delta across two meters.
            src["entity_id"] = entity_id
            src["last_value"] = None
        last_value = src["last_value"]
        last_ts = dt_util.parse_datetime(src["last_ts"]) if src["last_ts"] else None
        if last_value is None or last_ts is None:
            src["last_value"] = value_kwh
            src["last_ts"] = moment.isoformat()
            self.schedule_save()
            return False

        delta = value_kwh - last_value
        if delta < 0:
            if value_kwh >= last_value * (1 - RESET_TOLERANCE):
                # Small dip (rounding, measurement noise): ignore, keep the highest value.
                return False
            # Meter reset (new plug, counter back to zero).
            _LOGGER.debug("Meter of %s reset (%s → %s kWh)", entity_id, last_value, value_kwh)
            delta = value_kwh

        # Out-of-order timestamp: the energy goes to the moment of the value.
        start = max(last_ts, moment - timedelta(days=MAX_GAP_DAYS))
        start = min(start, moment - timedelta(seconds=1))
        self._spread(src["days"], start=start, end=moment, delta=delta, ranges=ranges, tz=tz)
        src["last_value"] = value_kwh
        src["last_ts"] = max(moment, last_ts).isoformat()
        self.schedule_save()
        return delta > 0

    @staticmethod
    def _spread(
        days: dict[str, list[float]],
        *,
        start: datetime,
        end: datetime,
        delta: float,
        ranges: list[Range],
        tz: tzinfo,
    ) -> None:
        """Share the energy across days and buckets, in proportion to time."""
        if delta <= 0:
            return
        pieces = split_interval(start, end, ranges, tz)
        total = sum(seconds for _, _, seconds in pieces)
        for day, bucket, seconds in pieces:
            slot = days.setdefault(day.isoformat(), [0.0, 0.0])
            slot[0 if bucket == BUCKET_HP else 1] += delta * seconds / total

    def prune(self, today: date) -> None:
        """Drop days older than the retention."""
        oldest = (today - timedelta(days=RETENTION_DAYS)).isoformat()
        for src in self.sources.values():
            for day in [d for d in src["days"] if d < oldest]:
                del src["days"][day]

    def energy(self, source_id: str, first: date, last: date) -> tuple[float, float]:
        """Peak and off-peak kWh from first to last day, both included."""
        src = self.sources.get(source_id)
        if src is None or last < first:
            return 0.0, 0.0
        hp = hc = 0.0
        low, high = first.isoformat(), last.isoformat()
        for day, (day_hp, day_hc) in src["days"].items():
            if low <= day <= high:
                hp += day_hp
                hc += day_hc
        return hp, hc

    def daily(self, source_id: str, first: date, last: date) -> list[tuple[date, float, float]]:
        """(day, peak kWh, off-peak kWh) from first to last day, both included."""
        src = self.sources.get(source_id)
        if src is None or last < first:
            return []
        low, high = first.isoformat(), last.isoformat()
        return [
            (date.fromisoformat(day), day_hp, day_hc)
            for day, (day_hp, day_hc) in sorted(src["days"].items())
            if low <= day <= high
        ]

    def data_since(self, source_id: str) -> date | None:
        """First day with data for a source (or first value seen)."""
        src = self.sources.get(source_id)
        if src is None:
            return None
        if src["days"]:
            return date.fromisoformat(min(src["days"]))
        if src["last_ts"]:
            parsed = dt_util.parse_datetime(src["last_ts"])
            if parsed is not None:
                return dt_util.as_local(parsed).date()
        return None
