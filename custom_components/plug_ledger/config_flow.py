"""Config flow for Plug Ledger.

Setup: the Home Assistant host (mandatory energy meter) and the admin phone, then
the contract type, then only the prices of that contract, then the billing period.
Options: a menu — change the prices (correction or modification), enter a bill,
admin phone. Extra devices are added as subentries ("Add measured device").
"""

from __future__ import annotations

from collections.abc import Mapping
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
from .billing import apply_bill, bill_entry
from .const import (
    CHANGE_KINDS,
    CHANGE_MODIFICATION,
    CONF_BILLS,
    CONF_CHANGE_KIND,
    CONF_EFFECT_DATE,
    CONF_HC_RANGES,
    CONF_HOST_ENTITY,
    CONF_HOST_NAME,
    CONF_INDEX_HC,
    CONF_INDEX_HP,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_PRICE_BASE,
    CONF_PRICE_HC,
    CONF_PRICE_HP,
    CONF_READING_DATE,
    CONF_SOURCE_ENTITY,
    CONF_SOURCE_NAME,
    CONF_SUBSCRIPTION,
    CONF_TARIFF_TYPE,
    CONF_TARIFFS,
    DOMAIN,
    SUBENTRY_SOURCE,
    TARIFF_BASE,
    TARIFF_HPHC,
    TARIFF_TYPES,
    TITLE,
)
from .runtime import energy_kwh, resolve, stable_id
from .tariff import RangeError, apply_change, format_ranges, parse_ranges, tariff_entry

DEFAULT_HC_RANGES = "22:00-06:00"

_PRICE = selector.NumberSelector(
    selector.NumberSelectorConfig(min=0, max=10, step="any", mode=selector.NumberSelectorMode.BOX)
)
_MONEY = selector.NumberSelector(
    selector.NumberSelectorConfig(min=0, max=1000, step="any", mode=selector.NumberSelectorMode.BOX)
)
_INDEX = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0,
        max=100_000_000,
        step="any",
        unit_of_measurement="kWh",
        mode=selector.NumberSelectorMode.BOX,
    )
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


def _suggested(key: str, defaults: Mapping[str, Any]) -> vol.Optional:
    return vol.Optional(key, description={"suggested_value": defaults.get(key)})


def type_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    """First contract screen: base or peak / off-peak."""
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
            )
        }
    )


def prices_schema(tariff_type: str, defaults: Mapping[str, Any]) -> vol.Schema:
    """Second contract screen: only the prices of the chosen contract."""
    fields: dict[Any, Any] = {}
    if tariff_type == TARIFF_HPHC:
        fields[vol.Required(CONF_PRICE_HP, default=defaults.get(CONF_PRICE_HP, vol.UNDEFINED))] = (
            _PRICE
        )
        fields[vol.Required(CONF_PRICE_HC, default=defaults.get(CONF_PRICE_HC, vol.UNDEFINED))] = (
            _PRICE
        )
        fields[
            vol.Required(CONF_HC_RANGES, default=defaults.get(CONF_HC_RANGES, DEFAULT_HC_RANGES))
        ] = selector.TextSelector()
    else:
        fields[
            vol.Required(CONF_PRICE_BASE, default=defaults.get(CONF_PRICE_BASE, vol.UNDEFINED))
        ] = _PRICE
    fields[vol.Optional(CONF_SUBSCRIPTION, default=defaults.get(CONF_SUBSCRIPTION, 0.0))] = _MONEY
    return vol.Schema(fields)


def validate_prices(
    tariff_type: str, user_input: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Normalised tariff values, and errors per field."""
    values: dict[str, Any] = {
        CONF_TARIFF_TYPE: tariff_type,
        CONF_SUBSCRIPTION: float(user_input.get(CONF_SUBSCRIPTION) or 0.0),
    }
    errors: dict[str, str] = {}
    if tariff_type == TARIFF_HPHC:
        values[CONF_PRICE_HP] = float(user_input[CONF_PRICE_HP])
        values[CONF_PRICE_HC] = float(user_input[CONF_PRICE_HC])
        try:
            values[CONF_HC_RANGES] = format_ranges(parse_ranges(user_input[CONF_HC_RANGES]))
        except RangeError:
            errors[CONF_HC_RANGES] = "invalid_ranges"
    else:
        values[CONF_PRICE_BASE] = float(user_input[CONF_PRICE_BASE])
    return values, errors


def bill_schema(defaults: Mapping[str, Any], date_key: str) -> vol.Schema:
    """Reading date, next estimated reading, and the optional meter index."""
    return vol.Schema(
        {
            vol.Required(date_key, default=defaults[date_key]): selector.DateSelector(),
            vol.Required(
                CONF_NEXT_READING, default=defaults[CONF_NEXT_READING]
            ): selector.DateSelector(),
            _suggested(CONF_INDEX_HP, defaults): _INDEX,
            _suggested(CONF_INDEX_HC, defaults): _INDEX,
        }
    )


def _date(value: Any) -> date:
    return date.fromisoformat(str(value))


def current_tariff(options: Mapping[str, Any]) -> dict[str, Any]:
    """The last dated tariff, to prefill the forms."""
    return sorted(options[CONF_TARIFFS], key=lambda t: t["from"])[-1]


class PlugLedgerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1
    # 1.2: sensors stored by entity registry id. 1.3: dated tariffs and bills.
    MINOR_VERSION = 3

    def __init__(self) -> None:
        """Initialise."""
        self._data: dict[str, Any] = {}
        self._tariff_type = TARIFF_BASE
        self._tariff: dict[str, Any] = {}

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
        """Base or peak / off-peak."""
        if user_input is not None:
            self._tariff_type = user_input[CONF_TARIFF_TYPE]
            return await self.async_step_prices()
        return self.async_show_form(step_id="contract", data_schema=type_schema({}))

    async def async_step_prices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Only the prices of the chosen contract."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._tariff, errors = validate_prices(self._tariff_type, user_input)
            if not errors:
                return await self.async_step_billing()
        return self.async_show_form(
            step_id=f"prices_{self._tariff_type}",
            data_schema=prices_schema(self._tariff_type, user_input or {}),
            errors=errors,
        )

    async def async_step_prices_base(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Form of the base contract."""
        return await self.async_step_prices(user_input)

    async def async_step_prices_hp_hc(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Form of the peak / off-peak contract."""
        return await self.async_step_prices(user_input)

    async def async_step_billing(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Last reading, estimated next one, and the index of the last bill."""
        errors: dict[str, str] = {}
        if user_input is not None:
            last = _date(user_input[CONF_LAST_READING])
            following = _date(user_input[CONF_NEXT_READING])
            if following <= last:
                errors[CONF_NEXT_READING] = "next_before_last"
            else:
                options = {
                    CONF_TARIFFS: [tariff_entry(self._tariff)],
                    CONF_LAST_READING: last.isoformat(),
                    CONF_NEXT_READING: following.isoformat(),
                    CONF_BILLS: [
                        bill_entry(
                            last, user_input.get(CONF_INDEX_HP), user_input.get(CONF_INDEX_HC)
                        )
                    ],
                }
                return self.async_create_entry(title=TITLE, data=self._data, options=options)
        today = dt_util.now().date()
        defaults = {
            CONF_LAST_READING: today.isoformat(),
            CONF_NEXT_READING: (today + timedelta(days=365)).isoformat(),
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="billing", data_schema=bill_schema(defaults, CONF_LAST_READING), errors=errors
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
    """Change the prices, enter a bill, or change the admin phone."""

    def __init__(self) -> None:
        """Initialise."""
        self._tariff_type = TARIFF_BASE
        self._tariff: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menu."""
        return self.async_show_menu(step_id="init", menu_options=["tariff", "bill", "admin"])

    def _save(
        self, options: dict[str, Any], data: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        # One update, one reload (the update listener reloads the entry).
        self.hass.config_entries.async_update_entry(
            self.config_entry, data=data or self.config_entry.data, options=options
        )
        return self.async_create_entry(data=options)

    async def async_step_tariff(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Contract type, prefilled with the tariff in force."""
        if user_input is not None:
            self._tariff_type = user_input[CONF_TARIFF_TYPE]
            return await self.async_step_prices()
        return self.async_show_form(
            step_id="tariff", data_schema=type_schema(current_tariff(self.config_entry.options))
        )

    async def async_step_prices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Only the prices of the chosen contract."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._tariff, errors = validate_prices(self._tariff_type, user_input)
            if not errors:
                return await self.async_step_change()
        defaults = {**current_tariff(self.config_entry.options), **(user_input or {})}
        return self.async_show_form(
            step_id=f"prices_{self._tariff_type}",
            data_schema=prices_schema(self._tariff_type, defaults),
            errors=errors,
        )

    async def async_step_prices_base(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Form of the base contract."""
        return await self.async_step_prices(user_input)

    async def async_step_prices_hp_hc(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Form of the peak / off-peak contract."""
        return await self.async_step_prices(user_input)

    async def async_step_change(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Correction (current period only) or modification (from a date)."""
        options = self.config_entry.options
        if user_input is not None:
            kind = user_input[CONF_CHANGE_KIND]
            effect = (
                _date(user_input[CONF_EFFECT_DATE])
                if kind == CHANGE_MODIFICATION and user_input.get(CONF_EFFECT_DATE)
                else None
            )
            tariffs = apply_change(
                list(options[CONF_TARIFFS]),
                self._tariff,
                kind,
                effect=effect,
                period_start=_date(options[CONF_LAST_READING]),
            )
            return self._save({**options, CONF_TARIFFS: tariffs})
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CHANGE_KIND, default=CHANGE_MODIFICATION
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=CHANGE_KINDS,
                        translation_key=CONF_CHANGE_KIND,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(
                    CONF_EFFECT_DATE, default=dt_util.now().date().isoformat()
                ): selector.DateSelector(),
            }
        )
        return self.async_show_form(
            step_id="change",
            data_schema=schema,
            description_placeholders={"period_start": options[CONF_LAST_READING]},
        )

    async def async_step_bill(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new bill: actual reading date, next estimated one, index."""
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            new, errors = apply_bill(
                options,
                reading=_date(user_input[CONF_READING_DATE]),
                following=_date(user_input[CONF_NEXT_READING]),
                index_hp=user_input.get(CONF_INDEX_HP),
                index_hc=user_input.get(CONF_INDEX_HC),
            )
            if not errors:
                return self._save(new)
        due = _date(options[CONF_NEXT_READING])
        defaults = {
            CONF_READING_DATE: due.isoformat(),
            CONF_NEXT_READING: (due + timedelta(days=365)).isoformat(),
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="bill",
            data_schema=bill_schema(defaults, CONF_READING_DATE),
            errors=errors,
            description_placeholders={"last_reading": options[CONF_LAST_READING]},
        )

    async def async_step_admin(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Admin phone."""
        entry = self.config_entry
        if user_input is not None:
            data = {
                **entry.data,
                CONF_ADMIN_NOTIFY_TARGET: normalize_target(
                    user_input.get(CONF_ADMIN_NOTIFY_TARGET)
                ),
            }
            return self._save(dict(entry.options), data)
        schema = vol.Schema(_admin_field(self.hass, entry.data.get(CONF_ADMIN_NOTIFY_TARGET)))
        return self.async_show_form(step_id="admin", data_schema=schema)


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
