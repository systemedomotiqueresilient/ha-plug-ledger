"""Diagnostics: configuration and counts, no meter history."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .admin_phone import CONF_ADMIN_NOTIFY_TARGET
from .const import VERSION
from .runtime import PlugLedgerConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PlugLedgerConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    data = {k: v for k, v in entry.data.items() if k != CONF_ADMIN_NOTIFY_TARGET}
    data["admin_phone_set"] = bool(entry.data.get(CONF_ADMIN_NOTIFY_TARGET))
    sources = []
    for source in runtime.sources:
        stored = runtime.ledger.sources.get(source.source_id, {})
        since = runtime.ledger.data_since(source.source_id)
        sources.append(
            {
                "source": "host" if source.subentry_id is None else "device",
                "entity_id": source.entity_id,
                "followed_by_registry_id": source.meter != source.entity_id,
                "days_recorded": len(stored.get("days", {})),
                "data_since": since.isoformat() if since else None,
                "has_last_value": stored.get("last_value") is not None,
            }
        )
    return {
        "version": VERSION,
        "data": data,
        "options": dict(entry.options),
        "currency": hass.config.currency,
        "sources": sources,
    }
