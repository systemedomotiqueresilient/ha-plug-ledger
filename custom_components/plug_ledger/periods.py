"""Costs over the periods shown by the sensors.

Pure computation from the ledger and the tariff, at a given local time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from .const import MIN_ESTIMATE_SECONDS
from .ledger import Ledger
from .tariff import TariffSchedule

KEY_YESTERDAY = "cost_yesterday"
KEY_LAST_7_DAYS = "cost_last_7_days"
KEY_CURRENT_MONTH = "cost_current_month"
KEY_BILLING_PERIOD = "cost_billing_period"
KEY_PROJECTED = "cost_projected_billing_period"

PERIOD_KEYS = (KEY_YESTERDAY, KEY_LAST_7_DAYS, KEY_CURRENT_MONTH, KEY_BILLING_PERIOD)
ALL_KEYS = (*PERIOD_KEYS, KEY_PROJECTED)


@dataclass
class Result:
    """Value of one sensor and its attributes."""

    value: float | None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Context:
    """Everything a computation needs."""

    ledger: Ledger
    schedule: TariffSchedule
    now: datetime  # local time
    last_reading: date
    next_reading: date


def cost(ctx: Context, source_id: str, first: date, last: date) -> float:
    """Cost of a source from first to last day, each day at its own prices."""
    return ctx.schedule.cost(ctx.ledger.daily(source_id, first, last))


def _window(ctx: Context, key: str) -> tuple[date, date]:
    today = ctx.now.date()
    if key == KEY_YESTERDAY:
        day = today - timedelta(days=1)
        return day, day
    if key == KEY_LAST_7_DAYS:
        return today - timedelta(days=7), today - timedelta(days=1)
    if key == KEY_CURRENT_MONTH:
        return today.replace(day=1), today
    return ctx.last_reading, today


def period_cost(ctx: Context, source_id: str, key: str) -> Result:
    """Cost of a source over one of the fixed periods."""
    since = ctx.ledger.data_since(source_id)
    if since is None:
        return Result(None)
    first, last = _window(ctx, key)
    hp, hc = ctx.ledger.energy(source_id, first, last)
    return Result(
        round(cost(ctx, source_id, first, last), 2),
        {
            "period_start": first.isoformat(),
            "period_end": last.isoformat(),
            "energy_kwh": round(hp + hc, 3),
            "energy_peak_kwh": round(hp, 3),
            "energy_off_peak_kwh": round(hc, 3),
            "data_since": since.isoformat(),
            "complete": since <= first,
        },
    )


def average_daily_cost(ctx: Context, source_id: str) -> tuple[float | None, int]:
    """Average over the last complete days with data (up to 7), else today so far.

    Returns (average, number of complete days used; 0 means today's estimate).
    """
    since = ctx.ledger.data_since(source_id)
    if since is None:
        return None, 0
    today = ctx.now.date()
    first = max(since, today - timedelta(days=7))
    complete_days = (today - first).days
    if complete_days > 0:
        yesterday = today - timedelta(days=1)
        return cost(ctx, source_id, first, yesterday) / complete_days, complete_days
    midnight = ctx.now.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = (ctx.now - midnight).total_seconds()
    if elapsed < MIN_ESTIMATE_SECONDS:
        return None, 0
    return cost(ctx, source_id, today, today) * 86400 / elapsed, 0


def projected_cost(ctx: Context, source_id: str) -> Result:
    """Cost expected for the whole billing period, and per year.

    Measured cost so far, plus the average daily cost for the days without
    data (before the first measurement) and for the days left.
    """
    average, days_used = average_daily_cost(ctx, source_id)
    since = ctx.ledger.data_since(source_id)
    if average is None or since is None:
        return Result(None)
    today = ctx.now.date()
    so_far = cost(ctx, source_id, ctx.last_reading, today)
    missing = max(0, (min(since, ctx.next_reading) - ctx.last_reading).days)
    midnight = ctx.now.replace(hour=0, minute=0, second=0, microsecond=0)
    rest_of_today = 1 - (ctx.now - midnight).total_seconds() / 86400
    remaining = max(0.0, (ctx.next_reading - today).days - 1 + rest_of_today)
    if today >= ctx.next_reading:
        remaining = 0.0
    estimated_days = missing + remaining
    return Result(
        round(so_far + average * estimated_days, 2),
        {
            "period_start": ctx.last_reading.isoformat(),
            "period_end": ctx.next_reading.isoformat(),
            "measured_cost": round(so_far, 2),
            "average_daily_cost": round(average, 3),
            "average_based_on_days": days_used,
            "estimated_days": round(estimated_days, 1),
            "projected_annual_cost": round(average * 365, 2),
            "data_since": since.isoformat(),
        },
    )


def compute(ctx: Context, source_id: str, key: str) -> Result:
    """Value of the sensor `key` for a source."""
    if key == KEY_PROJECTED:
        return projected_cost(ctx, source_id)
    return period_cost(ctx, source_id, key)
