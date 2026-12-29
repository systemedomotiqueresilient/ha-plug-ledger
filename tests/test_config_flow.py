"""Config flow (separate contract screens), options menu, reconfigure, subentries."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.plug_ledger.const import DOMAIN

from .conftest import ENERGY, HOST, PLUG


async def _start(hass: HomeAssistant) -> dict:
    hass.states.async_set(HOST, "12.5", ENERGY)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"host_entity": HOST, "host_name": " ", "admin_notify_target": "notify.mobile_app_x"},
    )


async def test_host_errors(hass: HomeAssistant, europe) -> None:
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


async def test_base_contract_shows_only_its_price(hass: HomeAssistant, europe) -> None:
    result = await _start(hass)
    assert result["step_id"] == "contract"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff_type": "base"}
    )
    assert result["step_id"] == "prices_base"
    fields = {str(key) for key in result["data_schema"].schema}
    assert fields == {"price_base", "subscription"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"price_base": 0.2016, "subscription": 15.5}
    )
    assert result["step_id"] == "billing"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"last_reading": "2026-09-21", "next_reading": "2026-09-01"},
    )
    assert result["errors"] == {"next_reading": "next_before_last"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"last_reading": "2026-09-21", "next_reading": "2027-09-18", "index_hp": 41250},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "host_entity": HOST,
        "host_name": "Home Assistant",
        "admin_notify_target": "notify.mobile_app_x",
    }
    assert result["options"] == {
        "tariffs": [
            {"from": "", "tariff_type": "base", "price_base": 0.2016, "subscription": 15.5}
        ],
        "last_reading": "2026-09-21",
        "next_reading": "2027-09-18",
        "bills": [{"reading_date": "2026-09-21", "index_hp": 41250.0}],
    }

    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert again["reason"] == "single_instance_allowed"


async def test_peak_off_peak_contract(hass: HomeAssistant, europe) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff_type": "hp_hc"}
    )
    assert result["step_id"] == "prices_hp_hc"
    fields = {str(key) for key in result["data_schema"].schema}
    assert fields == {"price_hp", "price_hc", "hc_ranges", "subscription"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"price_hp": 0.27, "price_hc": 0.2, "hc_ranges": "bad"}
    )
    assert result["errors"] == {"hc_ranges": "invalid_ranges"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"price_hp": 0.27, "price_hc": 0.2, "hc_ranges": "22h30-6h30"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"last_reading": "2026-09-21", "next_reading": "2027-09-18"}
    )
    assert result["options"]["tariffs"] == [
        {
            "from": "",
            "tariff_type": "hp_hc",
            "price_hp": 0.27,
            "price_hc": 0.2,
            "hc_ranges": "22:30-06:30",
            "subscription": 0.0,
        }
    ]
    assert result["options"]["bills"] == [{"reading_date": "2026-09-21"}]


async def _options(hass: HomeAssistant, entry, choice: str) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": choice}
    )


async def test_options_modification_keeps_old_prices(hass: HomeAssistant, loaded_entry) -> None:
    result = await _options(hass, loaded_entry, "tariff")
    assert result["step_id"] == "tariff"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"tariff_type": "base"}
    )
    assert result["step_id"] == "prices_base"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"price_base": 0.22, "subscription": 16.0}
    )
    assert result["step_id"] == "change"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"change_kind": "modification", "effect_date": "2027-02-01"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    tariffs = loaded_entry.options["tariffs"]
    assert [t["from"] for t in tariffs] == ["", "2027-02-01"]
    assert tariffs[0]["price_hp"] == 0.25
    assert tariffs[1]["price_base"] == 0.22
    schedule = loaded_entry.runtime_data.schedule
    assert len(schedule.entries) == 2


async def test_options_correction_and_range_error(hass: HomeAssistant, loaded_entry) -> None:
    result = await _options(hass, loaded_entry, "tariff")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"tariff_type": "hp_hc"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"price_hp": 0.3, "price_hc": 0.21, "hc_ranges": "nope"}
    )
    assert result["errors"] == {"hc_ranges": "invalid_ranges"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"price_hp": 0.3, "price_hc": 0.21, "hc_ranges": "22:00-06:00"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"change_kind": "correction"}
    )
    await hass.async_block_till_done()
    tariffs = loaded_entry.options["tariffs"]
    # The first tariff started before the current period: the past keeps it.
    assert [t["from"] for t in tariffs] == ["", "2026-09-21"]
    assert tariffs[1]["price_hp"] == 0.3


async def test_options_bill(hass: HomeAssistant, loaded_entry) -> None:
    result = await _options(hass, loaded_entry, "bill")
    assert result["step_id"] == "bill"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"reading_date": "2026-09-01", "next_reading": "2027-09-01"}
    )
    assert result["errors"] == {"reading_date": "before_last"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "reading_date": "2027-09-21",
            "next_reading": "2028-09-18",
            "index_hp": 1000,
            "index_hc": 500,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded_entry.options["last_reading"] == "2027-09-21"
    assert loaded_entry.options["bills"][-1] == {
        "reading_date": "2027-09-21",
        "index_hp": 1000.0,
        "index_hc": 500.0,
    }


async def test_options_admin(hass: HomeAssistant, loaded_entry) -> None:
    result = await _options(hass, loaded_entry, "admin")
    assert result["step_id"] == "admin"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded_entry.data["admin_notify_target"] is None
    assert loaded_entry.options["tariffs"][0]["price_hp"] == 0.25


async def test_reconfigure(hass: HomeAssistant, loaded_entry) -> None:
    hass.states.async_set(PLUG, "5", ENERGY)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": loaded_entry.entry_id},
    )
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
