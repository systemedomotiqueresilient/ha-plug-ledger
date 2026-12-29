"""Setup, sensors, subentries, midnight, repair, notification, diagnostics, removal."""

from __future__ import annotations

from datetime import timedelta
from types import MappingProxyType
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.plug_ledger.const import (
    CONF_NEXT_READING,
    DOMAIN,
    ISSUE_READING_DUE,
)
from custom_components.plug_ledger.diagnostics import async_get_config_entry_diagnostics
from custom_components.plug_ledger.runtime import energy_kwh, reading_due_message

from .conftest import ENERGY, HOST, PLUG

HOST_YESTERDAY = "sensor.lenovo_proxmox_cost_yesterday"
HOST_MONTH = "sensor.lenovo_proxmox_cost_this_month"
HOST_PROJECTED = "sensor.lenovo_proxmox_projected_cost_current_bill"


async def test_setup_creates_sensors(hass: HomeAssistant, loaded_entry) -> None:
    assert loaded_entry.state is ConfigEntryState.LOADED
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    assert len(entities) == 8  # five costs + admin phone, two on the contract device
    admin = hass.states.get("sensor.lenovo_proxmox_admin_phone")
    assert admin.state == "notify.mobile_app_phone"
    assert admin.attributes["admin_phone_convention"] == 1
    month = hass.states.get(HOST_MONTH)
    assert month.state == "0.0"
    assert month.attributes["unit_of_measurement"] == "EUR"
    assert month.attributes["source_entity"] == HOST


async def test_energy_is_counted(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, loaded_entry
) -> None:
    freezer.move_to(dt_util.now() + timedelta(hours=1))
    hass.states.async_set(HOST, "101.5", ENERGY)
    await hass.async_block_till_done()
    month = hass.states.get(HOST_MONTH)
    assert float(month.state) > 0
    assert month.attributes["energy_kwh"] == pytest.approx(1.5)
    # Unusable states are ignored.
    hass.states.async_set(HOST, "unavailable", ENERGY)
    hass.states.async_set(HOST, "oops", ENERGY)
    await hass.async_block_till_done()
    assert hass.states.get(HOST_MONTH).attributes["energy_kwh"] == pytest.approx(1.5)


async def test_midnight_moves_the_windows(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, loaded_entry
) -> None:
    freezer.move_to(dt_util.now() + timedelta(hours=1))
    hass.states.async_set(HOST, "102", ENERGY)
    await hass.async_block_till_done()
    tomorrow = dt_util.start_of_local_day() + timedelta(days=1, seconds=10)
    freezer.move_to(tomorrow)
    async_fire_time_changed(hass, tomorrow)
    await hass.async_block_till_done()
    yesterday = hass.states.get(HOST_YESTERDAY)
    assert float(yesterday.state) > 0
    assert hass.states.get(HOST_PROJECTED).state != "unknown"


def test_energy_kwh_units(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.wh", "1500", {"unit_of_measurement": "Wh"})
    hass.states.async_set("sensor.mwh", "0.002", {"unit_of_measurement": "MWh"})
    hass.states.async_set("sensor.w", "100", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.neg", "-1", {"unit_of_measurement": "kWh"})
    assert energy_kwh(hass.states.get("sensor.wh")) == 1.5
    assert energy_kwh(hass.states.get("sensor.mwh")) == 2.0
    assert energy_kwh(hass.states.get("sensor.w")) is None
    assert energy_kwh(hass.states.get("sensor.neg")) is None
    assert energy_kwh(None) is None


async def test_subentry_adds_a_device(hass: HomeAssistant, loaded_entry) -> None:
    hass.states.async_set(PLUG, "10", ENERGY)
    subentry = ConfigSubentry(
        data=MappingProxyType({"entity_id": PLUG, "name": "Radiateur salon"}),
        subentry_type="source",
        title="Radiateur salon",
        unique_id=PLUG,
    )
    hass.config_entries.async_add_subentry(loaded_entry, subentry)
    await hass.async_block_till_done()
    state = hass.states.get("sensor.radiateur_salon_cost_this_month")
    assert state is not None
    assert state.attributes["source_entity"] == PLUG
    registry = er.async_get(hass)
    entry = registry.async_get("sensor.radiateur_salon_cost_this_month")
    assert entry.config_subentry_id == subentry.subentry_id


async def test_reading_date_repair_and_notification(
    hass: HomeAssistant, europe, config_entry
) -> None:
    hass.states.async_set(HOST, "100", ENERGY)
    config_entry.add_to_hass(hass)
    today = dt_util.now().date()
    hass.config_entries.async_update_entry(
        config_entry,
        options={
            **config_entry.options,
            "last_reading": (today - timedelta(days=365)).isoformat(),
            CONF_NEXT_READING: today.isoformat(),
        },
    )
    with patch(
        "custom_components.plug_ledger.runtime.async_notify_admin", AsyncMock(return_value=True)
    ) as notify:
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        # Once only, even after a new check.
        config_entry.runtime_data.check_reading_date()
        await hass.async_block_till_done()
    assert notify.call_count == 1
    assert "date de relevé" not in notify.call_args.args[2]  # English instance
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_READING_DUE)
    assert issue is not None
    assert issue.is_fixable

    # Fix flow: actual date, next estimated date.
    from homeassistant.components.repairs import (  # noqa: PLC0415
        DOMAIN as REPAIRS_DOMAIN,
    )
    from homeassistant.setup import async_setup_component  # noqa: PLC0415

    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    from custom_components.plug_ledger.repairs import async_create_fix_flow  # noqa: PLC0415

    flow = await async_create_fix_flow(hass, ISSUE_READING_DUE, issue.data)
    flow.hass = hass
    result = await flow.async_step_init()
    assert result["step_id"] == "confirm"
    result = await flow.async_step_confirm(
        {"reading_date": today.isoformat(), "next_reading": today.isoformat()}
    )
    assert result["errors"] == {"next_reading": "next_before_last"}
    nxt = (today + timedelta(days=360)).isoformat()
    result = await flow.async_step_confirm(
        {"reading_date": today.isoformat(), "next_reading": nxt, "index_hp": 1200}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert config_entry.options[CONF_NEXT_READING] == nxt
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_READING_DUE) is None

    gone = await async_create_fix_flow(hass, ISSUE_READING_DUE, {"entry_id": "nope"})
    gone.hass = hass
    assert (await gone.async_step_init())["reason"] == "entry_not_found"


def test_reading_due_message_languages(hass: HomeAssistant) -> None:
    from datetime import date  # noqa: PLC0415

    hass.config.language = "fr"
    title, message = reading_due_message(hass, date(2027, 9, 18))
    assert "relevé" in title
    assert "18/09/2027" in message
    hass.config.language = "en"
    assert "2027-09-18" in reading_due_message(hass, date(2027, 9, 18))[1]


async def test_invalid_options(hass: HomeAssistant, europe, config_entry) -> None:
    config_entry.add_to_hass(hass)
    tariffs = [{**config_entry.options["tariffs"][0], "hc_ranges": "nonsense"}]
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "tariffs": tariffs}
    )
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_diagnostics_unload_and_remove(
    hass: HomeAssistant, hass_storage, loaded_entry
) -> None:
    diag = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert diag["data"]["admin_phone_set"] is True
    assert "admin_notify_target" not in diag["data"]
    assert diag["sources"][0]["source"] == "host"
    assert diag["sources"][0]["has_last_value"] is True
    assert await hass.config_entries.async_unload(loaded_entry.entry_id)
    assert f"plug_ledger.{loaded_entry.entry_id}" in hass_storage
    assert await hass.config_entries.async_remove(loaded_entry.entry_id)
    await hass.async_block_till_done()
    assert f"plug_ledger.{loaded_entry.entry_id}" not in hass_storage


async def test_save_on_stop(hass: HomeAssistant, hass_storage, loaded_entry) -> None:
    hass.bus.async_fire("homeassistant_stop")
    await hass.async_block_till_done()
    assert f"plug_ledger.{loaded_entry.entry_id}" in hass_storage
