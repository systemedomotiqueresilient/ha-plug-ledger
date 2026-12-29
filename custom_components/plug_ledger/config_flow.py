"""Config flow for Plug Ledger.

1. The Home Assistant host (mandatory energy meter), the admin phone.
2. The contract: base or peak / off-peak, prices and off-peak ranges.
3. The billing period: last meter reading and estimated next one.
Extra devices are added as subentries ("Add measured device").
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import ATTR_DEVICE_CLASS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .admin_phone import CONF_ADMIN_NOTIFY_TARGET, normalize_target, suggest_admin_target
from .const import (
    CONF_HC_RANGES,
    CONF_HOST_ENTITY,
    CONF_HOST_NAME,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_PRICE_BASE,
    CONF_PRICE_HC,
    CONF_PRICE_HP,
    CONF_SOURCE_ENTITY,
    CONF_SOURCE_NAME,
    CONF_TARIFF_TYPE,
    DOMAIN,
    SUBENTRY_SOURCE,
    TARIFF_BASE,
    TARIFF_HPHC,
    TARIFF_TYPES,
    TITLE,
)
from .runtime import energy_kwh, resolve, stable_id
from .tariff import RangeError, format_ranges, parse_ranges

DEFAULT_HC_RANGES = "22:00-06:00"

_PRICE = selector.NumberSelector(
    selector.NumberSelectorConfig(min=0, max=10, step="any", mode=selector.NumberSelectorMode.BOX)
)
_ENERGY_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.ENERGY)
)


def check_energy_entity(hass: HomeAssistant, entity_id: str) -> str | None:
    """Error key, or None when the entity can be followed."""
    state = hass.states.get(entity_id)
    if state is None:
        return "entity_not_found"
    if state.attributes.get(ATTR_DEVICE_CLASS) != SensorDeviceClass.ENERGY:
        return "not_energy"
    if energy_kwh(state) is None and state.state not in ("unavailable", "unknown"):
        return "unsupported_unit"
    return None


def _admin_field(hass: HomeAssistant, current: str | None) -> dict[Any, Any]:
    default, choices = suggest_admin_target(hass, current)
    key = (
        vol.Optional(CONF_ADMIN_NOTIFY_TARGET, description={"suggested_value": default})
        if default
        else vol.Optional(CONF_ADMIN_NOTIFY_TARGET)
    )
    return {
        key: selector.SelectSelector(
            selector.SelectSelectorConfig(options=choices, custom_value=True)
        )
    }


def _contract_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_TARIFF_TYPE, default=defaults.get(CONF_TARIFF_TYPE, TARIFF_BASE)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=TARIFF_TYPES,
                    translation_key=CONF_TARIFF_TYPE,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional(
                CONF_PRICE_BASE, description={"suggested_value": defaults.get(CONF_PRICE_BASE)}
            ): _PRICE,
            vol.Optional(
                CONF_PRICE_HP, description={"suggested_value": defaults.get(CONF_PRICE_HP)}
            ): _PRICE,
            vol.Optional(
                CONF_PRICE_HC, description={"suggested_value": defaults.get(CONF_PRICE_HC)}
            ): _PRICE,
            vol.Optional(
                CONF_HC_RANGES, default=defaults.get(CONF_HC_RANGES, DEFAULT_HC_RANGES)
            ): selector.TextSelector(),
            vol.Required(
                CONF_LAST_READING, default=defaults[CONF_LAST_READING]
            ): selector.DateSelector(),
            vol.Required(
                CONF_NEXT_READING, default=defaults[CONF_NEXT_READING]
            ): selector.DateSelector(),
        }
    )


def validate_contract(user_input: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Normalised options, and errors per field."""
    errors: dict[str, str] = {}
    options: dict[str, Any] = {CONF_TARIFF_TYPE: user_input[CONF_TARIFF_TYPE]}
    if options[CONF_TARIFF_TYPE] == TARIFF_HPHC:
        for key in (CONF_PRICE_HP, CONF_PRICE_HC):
            if user_input.get(key) is None:
                errors[key] = "price_required"
            else:
                options[key] = float(user_input[key])
        try:
            options[CONF_HC_RANGES] = format_ranges(
                parse_ranges(user_input.get(CONF_HC_RANGES, ""))
            )
        except RangeError:
            errors[CONF_HC_RANGES] = "invalid_ranges"
    elif user_input.get(CONF_PRICE_BASE) is None:
        errors[CONF_PRICE_BASE] = "price_required"
    else:
        options[CONF_PRICE_BASE] = float(user_input[CONF_PRICE_BASE])
    last = date.fromisoformat(str(user_input[CONF_LAST_READING]))
    following = date.fromisoformat(str(user_input[CONF_NEXT_READING]))
    if following <= last:
        errors[CONF_NEXT_READING] = "next_before_last"
    options[CONF_LAST_READING] = last.isoformat()
    options[CONF_NEXT_READING] = following.isoformat()
    return options, errors


def default_dates() -> dict[str, str]:
    """A yearly reading: today as last reading, in one year as the next one."""
    today = dt_util.now().date()
    return {
        CONF_LAST_READING: today.isoformat(),
        CONF_NEXT_READING: (today + timedelta(days=365)).isoformat(),
    }


class PlugLedgerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1
    # 1.2: sensors stored by entity registry id (renames are followed).
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Initialise."""
        self._data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The Home Assistant host and the admin phone."""
        errors: dict[str, str] = {}
        if user_input is not None:
            error = check_energy_entity(self.hass, user_input[CONF_HOST_ENTITY])
            if error is None:
                self._data = {
                    CONF_HOST_ENTITY: stable_id(self.hass, user_input[CONF_HOST_ENTITY]),
                    CONF_HOST_NAME: user_input[CONF_HOST_NAME].strip() or "Home Assistant",
                    CONF_ADMIN_NOTIFY_TARGET: normalize_target(
                        user_input.get(CONF_ADMIN_NOTIFY_TARGET)
                    ),
                }
                return await self.async_step_contract()
            errors[CONF_HOST_ENTITY] = error
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST_ENTITY): _ENERGY_ENTITY,
                vol.Required(CONF_HOST_NAME, default="Home Assistant"): selector.TextSelector(),
                **_admin_field(self.hass, None),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    async def async_step_contract(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prices, off-peak ranges and billing period."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options, errors = validate_contract(user_input)
            if not errors:
                return self.async_create_entry(title=TITLE, data=self._data, options=options)
        defaults = {**default_dates(), **(user_input or {})}
        return self.async_show_form(
            step_id="contract", data_schema=_contract_schema(defaults), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the meter of the Home Assistant host."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = check_energy_entity(self.hass, user_input[CONF_HOST_ENTITY])
            if error is None:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_HOST_ENTITY: stable_id(self.hass, user_input[CONF_HOST_ENTITY]),
                        CONF_HOST_NAME: user_input[CONF_HOST_NAME].strip() or "Home Assistant",
                    },
                )
            errors[CONF_HOST_ENTITY] = error
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST_ENTITY,
                    default=resolve(self.hass, entry.data[CONF_HOST_ENTITY]) or vol.UNDEFINED,
                ): _ENERGY_ENTITY,
                vol.Required(
                    CONF_HOST_NAME, default=entry.data[CONF_HOST_NAME]
                ): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PlugLedgerOptionsFlow:
        """Options flow."""
        return PlugLedgerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Measured devices besides the host."""
        return {SUBENTRY_SOURCE: SourceSubentryFlow}


class PlugLedgerOptionsFlow(OptionsFlow):
    """Change the contract, the billing period or the admin phone."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One form for everything that can change."""
        entry = self.config_entry
        errors: dict[str, str] = {}
        if user_input is not None:
            options, errors = validate_contract(user_input)
            if not errors:
                data = {
                    **entry.data,
                    CONF_ADMIN_NOTIFY_TARGET: normalize_target(
                        user_input.get(CONF_ADMIN_NOTIFY_TARGET)
                    ),
                }
                # One update, one reload (the update listener reloads the entry).
                self.hass.config_entries.async_update_entry(entry, data=data, options=options)
                return self.async_create_entry(data=options)
        defaults = {**entry.options, **(user_input or {})}
        schema = _contract_schema(defaults).extend(
            _admin_field(self.hass, entry.data.get(CONF_ADMIN_NOTIFY_TARGET))
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)


class SourceSubentryFlow(ConfigSubentryFlow):
    """Add a measured device: a smart plug, a pilot wire module with metering…"""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Choose the energy sensor and a name."""
        entry = self._get_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            entity_id = user_input[CONF_SOURCE_ENTITY]
            meters = [entry.data[CONF_HOST_ENTITY]] + [
                sub.data[CONF_SOURCE_ENTITY] for sub in entry.subentries.values()
            ]
            used = {resolve(self.hass, meter) for meter in meters}
            error = "already_followed" if entity_id in used else None
            error = error or check_energy_entity(self.hass, entity_id)
            if error is None:
                name = user_input[CONF_SOURCE_NAME].strip() or entity_id
                meter = stable_id(self.hass, entity_id)
                return self.async_create_entry(
                    title=name,
                    data={CONF_SOURCE_ENTITY: meter, CONF_SOURCE_NAME: name},
                    unique_id=meter,
                )
            errors[CONF_SOURCE_ENTITY] = error
        schema = vol.Schema(
            {
                vol.Required(CONF_SOURCE_ENTITY): _ENERGY_ENTITY,
                vol.Required(CONF_SOURCE_NAME): selector.TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )
