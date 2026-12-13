"""Repair: the estimated reading date has come, enter the actual one."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector
import voluptuous as vol

from .const import CONF_LAST_READING, CONF_NEXT_READING, ISSUE_READING_DUE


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
        """Actual reading date, and the estimated next one."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return self.async_abort(reason="entry_not_found")
        errors: dict[str, str] = {}
        if user_input is not None:
            last = date.fromisoformat(str(user_input[CONF_LAST_READING]))
            following = date.fromisoformat(str(user_input[CONF_NEXT_READING]))
            if following <= last:
                errors[CONF_NEXT_READING] = "next_before_last"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    options={
                        **entry.options,
                        CONF_LAST_READING: last.isoformat(),
                        CONF_NEXT_READING: following.isoformat(),
                    },
                )
                return self.async_create_entry(data={})
        due = date.fromisoformat(entry.options[CONF_NEXT_READING])
        schema = vol.Schema(
            {
                vol.Required(CONF_LAST_READING, default=due.isoformat()): selector.DateSelector(),
                vol.Required(
                    CONF_NEXT_READING, default=(due + timedelta(days=365)).isoformat()
                ): selector.DateSelector(),
            }
        )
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
