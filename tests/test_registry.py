"""0.1.1: sensors followed by entity registry id (renames, migration, missing sensor)."""

from __future__ import annotations

from datetime import timedelta
from types import MappingProxyType

from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.plug_ledger.const import DOMAIN

from .conftest import ENERGY, OPTIONS, OPTIONS_V12

HOST_MONTH = "sensor.lenovo_proxmox_cost_this_month"


def _register(hass: HomeAssistant, unique_id: str, object_id: str) -> er.RegistryEntry:
    return er.async_get(hass).async_get_or_create(
        "sensor", "test", unique_id, suggested_object_id=object_id
    )


def _entry(data_host: str, minor_version: int = 2) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Plug Ledger",
        version=1,
        minor_version=minor_version,
        data={"host_entity": data_host, "host_name": "Lenovo Proxmox"},
        options=dict(OPTIONS_V12),
    )


async def test_rename_is_followed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, europe
) -> None:
    host = _register(hass, "host", "host_energy")
    hass.states.async_set(host.entity_id, "100", ENERGY)
    entry = _entry(host.id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    er.async_get(hass).async_update_entity(host.entity_id, new_entity_id="sensor.lenovo_energy")
    await hass.async_block_till_done()
    assert entry.data["host_entity"] == host.id  # nothing to rewrite
    freezer.move_to(dt_util.now() + timedelta(hours=1))
    hass.states.async_set("sensor.lenovo_energy", "101.5", ENERGY)
    await hass.async_block_till_done()
    month = hass.states.get(HOST_MONTH)
    assert month.attributes["source_entity"] == "sensor.lenovo_energy"
    # Same meter: the delta since 100 kWh is counted, not lost.
    assert month.attributes["energy_kwh"] == pytest.approx(1.5)


async def test_migration_keeps_the_baseline(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_storage, europe
) -> None:
    host = _register(hass, "host", "host_energy")
    plug = _register(hass, "plug", "radiator_energy")
    entry = _entry(host.entity_id, minor_version=1)
    entry.add_to_hass(hass)
    subentry = ConfigSubentry(
        data=MappingProxyType({"entity_id": plug.entity_id, "name": "Radiateur"}),
        subentry_type="source",
        title="Radiateur",
        unique_id=plug.entity_id,
    )
    hass.config_entries.async_add_subentry(entry, subentry)
    last = (dt_util.utcnow() - timedelta(hours=1)).isoformat()
    hass_storage[f"plug_ledger.{entry.entry_id}"] = {
        "version": 1,
        "key": f"plug_ledger.{entry.entry_id}",
        "data": {
            "sources": {
                "host": {
                    "entity_id": host.entity_id,
                    "last_value": 100.0,
                    "last_ts": last,
                    "days": {},
                }
            },
            "notified_reading": None,
        },
    }
    hass.states.async_set(host.entity_id, "102", ENERGY)
    hass.states.async_set(plug.entity_id, "5", ENERGY)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.minor_version == 3
    assert entry.options["tariffs"][0]["from"] == ""
    assert entry.options["tariffs"][0]["price_hp"] == 0.25
    assert entry.options["bills"] == [{"reading_date": "2026-09-21"}]
    assert entry.data["host_entity"] == host.id
    migrated = entry.subentries[subentry.subentry_id]
    assert migrated.data["entity_id"] == plug.id
    assert migrated.unique_id == plug.id
    assert hass.states.get(HOST_MONTH).attributes["energy_kwh"] == pytest.approx(2.0)


async def test_future_version_is_refused(hass: HomeAssistant, europe) -> None:
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={}, options=dict(OPTIONS))
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.MIGRATION_ERROR


async def test_missing_sensor_repair(hass: HomeAssistant, europe) -> None:
    host = _register(hass, "host", "host_energy")
    hass.states.async_set(host.entity_id, "100", ENERGY)
    entry = _entry(host.id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "source_missing_host") is None

    er.async_get(hass).async_remove(host.entity_id)
    await hass.async_block_till_done()
    issue = issues.async_get_issue(DOMAIN, "source_missing_host")
    assert issue is not None
    assert issue.translation_placeholders == {"name": "Lenovo Proxmox"}
    # Sensors stay, with the days already recorded.
    assert hass.states.get(HOST_MONTH) is not None
    assert hass.states.get(HOST_MONTH).attributes["source_entity"] is None

    # Back with a new sensor: the repair goes.
    again = _register(hass, "host2", "new_energy")
    hass.states.async_set(again.entity_id, "1", ENERGY)
    hass.config_entries.async_update_entry(entry, data={**entry.data, "host_entity": again.id})
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, "source_missing_host") is None

    # Removal of the integration drops a remaining repair.
    er.async_get(hass).async_remove(again.entity_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, "source_missing_host") is not None
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, "source_missing_host") is None


async def test_flows_store_the_registry_id(hass: HomeAssistant, europe) -> None:
    host = _register(hass, "host", "host_energy")
    plug = _register(hass, "plug", "radiator_energy")
    hass.states.async_set(host.entity_id, "10", ENERGY)
    hass.states.async_set(plug.entity_id, "5", ENERGY)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host_entity": host.entity_id, "host_name": "PC"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff_type": "base"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"price_base": 0.2})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"last_reading": "2026-09-21", "next_reading": "2027-09-18"}
    )
    entry = result["result"]
    assert entry.data["host_entity"] == host.id
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "source"), context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entity_id": host.entity_id, "name": "Again"}
    )
    assert result["errors"] == {"entity_id": "already_followed"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entity_id": plug.entity_id, "name": "Radiateur"}
    )
    await hass.async_block_till_done()
    subentry = next(iter(entry.subentries.values()))
    assert subentry.data["entity_id"] == plug.id

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    schema_keys = {str(key): key for key in result["data_schema"].schema}
    assert schema_keys["host_entity"].default() == host.entity_id
