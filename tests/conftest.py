"""Fixtures for Plug Ledger tests."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.plug_ledger.const import (
    CONF_HC_RANGES,
    CONF_HOST_ENTITY,
    CONF_HOST_NAME,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_PRICE_HC,
    CONF_PRICE_HP,
    CONF_TARIFF_TYPE,
    DOMAIN,
    TARIFF_HPHC,
)

HOST = "sensor.host_energy"
PLUG = "sensor.radiator_energy"
ENERGY = {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"}

# Options of config entry 1.2 (0.1.x), migrated to 1.3 at setup.
OPTIONS_V12: dict[str, Any] = {
    CONF_TARIFF_TYPE: TARIFF_HPHC,
    CONF_PRICE_HP: 0.25,
    CONF_PRICE_HC: 0.20,
    CONF_HC_RANGES: "22:00-06:00",
    CONF_LAST_READING: "2026-09-21",
    CONF_NEXT_READING: "2027-09-18",
}

OPTIONS: dict[str, Any] = {
    "tariffs": [
        {
            "from": "",
            CONF_TARIFF_TYPE: TARIFF_HPHC,
            CONF_PRICE_HP: 0.25,
            CONF_PRICE_HC: 0.20,
            CONF_HC_RANGES: "22:00-06:00",
            "subscription": 15.0,
        }
    ],
    CONF_LAST_READING: "2026-09-21",
    CONF_NEXT_READING: "2027-09-18",
    "bills": [{"reading_date": "2026-09-21"}],
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in every test."""
    return


@pytest.fixture
async def europe(hass):
    """Paris time zone and euro."""
    await hass.config.async_set_time_zone("Europe/Paris")
    hass.config.currency = "EUR"


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry with a peak / off-peak contract."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Plug Ledger",
        version=1,
        minor_version=3,
        data={
            CONF_HOST_ENTITY: HOST,
            CONF_HOST_NAME: "Lenovo Proxmox",
            "admin_notify_target": "notify.mobile_app_phone",
        },
        options=dict(OPTIONS),
    )


@pytest.fixture
async def loaded_entry(hass, europe, config_entry):
    """Set up the integration with the host meter at 100 kWh."""
    hass.states.async_set(HOST, "100", ENERGY)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
