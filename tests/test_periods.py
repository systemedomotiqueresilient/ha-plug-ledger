"""Costs over the periods and the projection."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.plug_ledger.ledger import Ledger
from custom_components.plug_ledger.periods import (
    KEY_BILLING_PERIOD,
    KEY_CURRENT_MONTH,
    KEY_LAST_7_DAYS,
    KEY_PROJECTED,
    KEY_YESTERDAY,
    Context,
    average_daily_cost,
    compute,
)
from custom_components.plug_ledger.tariff import TariffSchedule

PARIS = ZoneInfo("Europe/Paris")
TARIFF = TariffSchedule([{"from": "", "tariff_type": "base", "price_base": 0.25}])


def _ledger_with_days(hass, first: date, count: int, kwh: float = 1.0) -> Ledger:
    """`count` days of `kwh` peak energy from `first`."""
    ledger = Ledger(hass, "entry")
    days = {(first + timedelta(days=i)).isoformat(): [kwh, 0.0] for i in range(count)}
    ledger.sources["host"] = {
        "entity_id": "sensor.e",
        "last_value": 1,
        "last_ts": None,
        "days": days,
    }
    return ledger


def _ctx(ledger: Ledger, now: datetime) -> Context:
    return Context(
        ledger=ledger,
        schedule=TARIFF,
        now=now,
        last_reading=date(2026, 9, 21),
        next_reading=date(2027, 9, 21),
    )


async def test_fixed_periods(hass) -> None:
    ledger = _ledger_with_days(hass, date(2026, 11, 1), 43)  # up to 13 December included
    ctx = _ctx(ledger, datetime(2026, 12, 13, 12, tzinfo=PARIS))
    assert compute(ctx, "host", KEY_YESTERDAY).value == 0.25
    week = compute(ctx, "host", KEY_LAST_7_DAYS)
    assert week.value == 1.75
    assert week.attributes["period_start"] == "2026-12-06"
    assert week.attributes["complete"] is True
    assert compute(ctx, "host", KEY_CURRENT_MONTH).value == 3.25
    period = compute(ctx, "host", KEY_BILLING_PERIOD)
    assert period.value == 10.75
    assert period.attributes["complete"] is False
    assert period.attributes["data_since"] == "2026-11-01"
    assert compute(ctx, "missing", KEY_YESTERDAY).value is None


async def test_projection_with_missing_days(hass) -> None:
    ledger = _ledger_with_days(hass, date(2026, 11, 1), 43)
    ctx = _ctx(ledger, datetime(2026, 12, 13, 12, tzinfo=PARIS))
    result = compute(ctx, "host", KEY_PROJECTED)
    # 41 days without data before 1 Nov + 43 measured days + 281.5 days left.
    assert result.value == pytest.approx(0.25 * 365.5, abs=0.01)
    assert result.attributes["average_based_on_days"] == 7
    assert result.attributes["projected_annual_cost"] == pytest.approx(91.25)
    assert result.attributes["measured_cost"] == 10.75


async def test_projection_first_day_and_after_due_date(hass) -> None:
    ledger = _ledger_with_days(hass, date(2026, 12, 13), 1, kwh=0.5)
    early = _ctx(ledger, datetime(2026, 12, 13, 0, 30, tzinfo=PARIS))
    assert average_daily_cost(early, "host") == (None, 0)
    assert compute(early, "host", KEY_PROJECTED).value is None
    noon = _ctx(ledger, datetime(2026, 12, 13, 12, tzinfo=PARIS))
    average, days = average_daily_cost(noon, "host")
    assert days == 0
    assert average == pytest.approx(0.25)  # 0.125 in half a day
    late = Context(
        ledger=ledger,
        schedule=TARIFF,
        now=datetime(2026, 12, 13, 12, tzinfo=PARIS),
        last_reading=date(2025, 12, 1),
        next_reading=date(2026, 12, 1),
    )
    result = compute(late, "host", KEY_PROJECTED)
    assert result.attributes["estimated_days"] == 365  # all before the first data
    assert result.value == pytest.approx(0.125 + 0.25 * 365, abs=0.01)
