"""Plug Ledger: the electricity cost of each device, starting with the Home Assistant host.

Energy comes from the user's own meters (smart plugs, pilot wire modules with
metering…), the cost from the contract entered in the integration. Everything
stays local.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, ISSUE_READING_DUE
from .ledger import Ledger
from .runtime import PlugLedgerConfigEntry, PlugLedgerRuntime
from .tariff import RangeError

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: PlugLedgerConfigEntry) -> bool:
    """Set up Plug Ledger from a config entry."""
    ledger = Ledger(hass, entry.entry_id)
    await ledger.async_load()
    try:
        runtime = PlugLedgerRuntime(hass, entry, ledger)
    except (KeyError, ValueError, RangeError) as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="invalid_options",
            translation_placeholders={"error": str(err)},
        ) from err
    entry.runtime_data = runtime
    # First values recorded before the sensors are created: no "unknown" at start.
    runtime.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: PlugLedgerConfigEntry) -> None:
    """Options, data or subentries changed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PlugLedgerConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.ledger.async_save_now()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: PlugLedgerConfigEntry) -> None:
    """Integration removed: drop its repair (the ledger file goes with the entry)."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_READING_DUE)
    await Ledger(hass, entry.entry_id).async_remove()
