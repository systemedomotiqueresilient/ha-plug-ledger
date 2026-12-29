"""Repair: the estimated reading date has come, enter the actual one."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant

from .billing import apply_bill
from .config_flow import bill_schema
from .const import (
    CONF_INDEX_HC,
    CONF_INDEX_HP,
    CONF_NEXT_READING,
    CONF_READING_DATE,
    ISSUE_READING_DUE,
)


class ReadingDateFlow(RepairsFlow):
    """Freeze the billing period with the date printed on the bill."""

    def __init__(self, entry_id: str) -> None:
        """Initialise."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> data_entry_flow.FlowResult:
        """Ask for the dates."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> data_entry_flow.FlowResult:
        """Actual reading date, estimated next one, and the meter index."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return self.async_abort(reason="entry_not_found")
        errors: dict[str, str] = {}
        if user_input is not None:
            new, errors = apply_bill(
                entry.options,
                reading=date.fromisoformat(str(user_input[CONF_READING_DATE])),
                following=date.fromisoformat(str(user_input[CONF_NEXT_READING])),
                index_hp=user_input.get(CONF_INDEX_HP),
                index_hc=user_input.get(CONF_INDEX_HC),
            )
            if not errors:
                self.hass.config_entries.async_update_entry(entry, options=new)
                return self.async_create_entry(data={})
        due = date.fromisoformat(entry.options[CONF_NEXT_READING])
        defaults = {
            CONF_READING_DATE: due.isoformat(),
            CONF_NEXT_READING: (due + timedelta(days=365)).isoformat(),
            **(user_input or {}),
        }
        schema = bill_schema(defaults, CONF_READING_DATE)
        return self.async_show_form(
            step_id="confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={"date": due.isoformat()},
        )


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Flow of the reading date repair."""
    assert issue_id == ISSUE_READING_DUE
    return ReadingDateFlow(str((data or {}).get("entry_id", "")))
