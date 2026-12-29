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

from .const import (
    CONF_BILLS,
    CONF_HOST_ENTITY,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_READING_DATE,
    CONF_SOURCE_ENTITY,
    CONF_TARIFFS,
    DOMAIN,
    ISSUE_READING_DUE,
    ISSUE_SOURCE_MISSING,
    SUBENTRY_SOURCE,
)
from .ledger import Ledger
from .runtime import PlugLedgerConfigEntry, PlugLedgerRuntime, stable_id
from .tariff import RangeError, tariff_entry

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


async def async_migrate_entry(hass: HomeAssistant, entry: PlugLedgerConfigEntry) -> bool:
    """1.1 → 1.2: entity registry ids. 1.2 → 1.3: dated tariffs and bills."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        data = {**entry.data, CONF_HOST_ENTITY: stable_id(hass, entry.data[CONF_HOST_ENTITY])}
        for subentry in list(entry.subentries.values()):
            if subentry.subentry_type != SUBENTRY_SOURCE:
                continue
            meter = stable_id(hass, subentry.data[CONF_SOURCE_ENTITY])
            hass.config_entries.async_update_subentry(
                entry,
                subentry,
                data={**subentry.data, CONF_SOURCE_ENTITY: meter},
                unique_id=meter,
            )
        hass.config_entries.async_update_entry(entry, data=data, minor_version=2)
    if entry.minor_version < 3:
        old = dict(entry.options)
        options = {
            CONF_TARIFFS: [tariff_entry(old)],
            CONF_LAST_READING: old[CONF_LAST_READING],
            CONF_NEXT_READING: old[CONF_NEXT_READING],
            CONF_BILLS: [{CONF_READING_DATE: old[CONF_LAST_READING]}],
        }
        hass.config_entries.async_update_entry(entry, options=options, minor_version=3)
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
    for domain, issue_id in list(ir.async_get(hass).issues):
        if domain == DOMAIN and issue_id.startswith(f"{ISSUE_SOURCE_MISSING}_"):
            ir.async_delete_issue(hass, DOMAIN, issue_id)
    await Ledger(hass, entry.entry_id).async_remove()
