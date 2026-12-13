"""Config, options, reconfigure and subentry flows."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.plug_ledger.const import DOMAIN

from .conftest import ENERGY, HOST, OPTIONS, PLUG

CONTRACT_BASE = {
    "tariff_type": "base",
    "price_base": 0.2016,
    "last_reading": "2026-09-21",
    "next_reading": "2027-09-18",
}


async def test_full_flow_with_errors(hass: HomeAssistant, europe) -> None:
    hass.states.async_set(HOST, "12.5", ENERGY)
    hass.states.async_set("sensor.power", "100", {"device_class": "power"})
    hass.states.async_set(
        "sensor.weird", "3", {"device_class": "energy", "unit_of_measurement": "J"}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "user"

    for entity_id, error in (
        ("sensor.missing", "entity_not_found"),
        ("sensor.power", "not_energy"),
        ("sensor.weird", "unsupported_unit"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host_entity": entity_id, "host_name": "PC"}
        )
        assert result["errors"] == {"host_entity": error}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"host_entity": HOST, "host_name": " ", "admin_notify_target": "notify.mobile_app_x"},
    )
    assert result["step_id"] == "contract"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {k: v for k, v in CONTRACT_BASE.items() if k != "price_base"}
    )
    assert result["errors"] == {"price_base": "price_required"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "tariff_type": "hp_hc",
            "price_hp": 0.27,
            "hc_ranges": "bad",
            "last_reading": "2026-09-21",
            "next_reading": "2026-09-01",
        },
    )
    assert result["errors"] == {
        "price_hc": "price_required",
        "hc_ranges": "invalid_ranges",
        "next_reading": "next_before_last",
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CONTRACT_BASE)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "host_entity": HOST,
        "host_name": "Home Assistant",
        "admin_notify_target": "notify.mobile_app_x",
    }
    assert result["options"]["price_base"] == 0.2016

    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "single_instance_allowed"


async def test_options_flow(hass: HomeAssistant, loaded_entry) -> None:
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "hc_ranges": "nope", "admin_notify_target": "notify.x"}
    )
    assert result["errors"] == {"hc_ranges": "invalid_ranges"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "hc_ranges": "22h30-6h30", "price_hp": 0.3}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded_entry.options["hc_ranges"] == "22:30-06:30"
    assert loaded_entry.options["price_hp"] == 0.3
    assert loaded_entry.data["admin_notify_target"] is None
    assert loaded_entry.runtime_data.tariff.price_hp == 0.3


async def test_reconfigure(hass: HomeAssistant, loaded_entry) -> None:
    hass.states.async_set(PLUG, "5", ENERGY)
    result = await loaded_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host_entity": "sensor.missing", "host_name": "PC"}
    )
    assert result["errors"] == {"host_entity": "entity_not_found"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host_entity": PLUG, "host_name": "Mini PC"}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert loaded_entry.data["host_entity"] == PLUG
    assert loaded_entry.data["host_name"] == "Mini PC"


async def test_subentry_flow(hass: HomeAssistant, loaded_entry) -> None:
    hass.states.async_set(PLUG, "5", ENERGY)
    result = await hass.config_entries.subentries.async_init(
        (loaded_entry.entry_id, "source"), context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "user"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entity_id": HOST, "name": "Host again"}
    )
    assert result["errors"] == {"entity_id": "already_followed"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"entity_id": PLUG, "name": "Radiateur"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("sensor.radiateur_cost_this_month") is not None
    assert len(loaded_entry.runtime_data.sources) == 2
