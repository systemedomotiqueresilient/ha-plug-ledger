"""Cost sensors, one device per measurement source, and the admin phone sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .admin_phone import (
    ADMIN_TARGET_SUFFIX,
    CONF_ADMIN_NOTIFY_TARGET,
    admin_sensor_attributes,
    normalize_target,
)
from .const import DOMAIN, SOURCE_HOST, TITLE, VERSION
from .periods import ALL_KEYS, compute
from .runtime import PlugLedgerConfigEntry, PlugLedgerRuntime, Source

# Values are computed locally from the ledger, no polling.
PARALLEL_UPDATES = 0

DESCRIPTIONS = {
    key: SensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
    )
    for key in ALL_KEYS
}


def source_device(entry_id: str, source: Source) -> DeviceInfo:
    """One service device per measured source."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_{source.source_id}")},
        name=source.name,
        manufacturer=TITLE,
        model="Home Assistant host" if source.source_id == SOURCE_HOST else "Measured device",
        entry_type=DeviceEntryType.SERVICE,
        sw_version=VERSION,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PlugLedgerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors of every source."""
    runtime = entry.runtime_data
    for source in runtime.sources:
        entities: list[SensorEntity] = [
            CostSensor(runtime, source, DESCRIPTIONS[key]) for key in ALL_KEYS
        ]
        if source.source_id == SOURCE_HOST:
            entities.append(AdminTargetSensor(runtime, source))
        async_add_entities(entities, config_subentry_id=source.subentry_id)


class CostSensor(SensorEntity):
    """Cost of one source over one period."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        runtime: PlugLedgerRuntime,
        source: Source,
        description: SensorEntityDescription,
    ) -> None:
        """Initialise."""
        self.entity_description = description
        self._runtime = runtime
        self._source = source
        entry_id = runtime.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{source.source_id}_{description.key}"
        self._attr_device_info = source_device(entry_id, source)
        self._attr_native_unit_of_measurement = runtime.hass.config.currency
        self._value: float | None = None
        self._attributes: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        """Follow the updates of the source."""
        self._refresh()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._runtime.signal(self._source.source_id), self._updated
            )
        )

    def _refresh(self) -> None:
        result = compute(
            self._runtime.context(), self._source.source_id, self.entity_description.key
        )
        self._value = result.value
        self._attributes = {"source_entity": self._source.entity_id, **result.attributes}

    @callback
    def _updated(self) -> None:
        self._refresh()
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        """Cost, unknown until the source has given a first value."""
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Energy split, period and data coverage."""
        return self._attributes


class AdminTargetSensor(SensorEntity):
    """Admin phone convention of the SDR integrations (ha-sdr admin_phone)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "admin_notify_target"

    def __init__(self, runtime: PlugLedgerRuntime, source: Source) -> None:
        """Initialise."""
        entry = runtime.entry
        self._target = normalize_target(entry.data.get(CONF_ADMIN_NOTIFY_TARGET))
        self._attr_unique_id = f"{entry.entry_id}{ADMIN_TARGET_SUFFIX}"
        self._attr_device_info = source_device(entry.entry_id, source)

    @property
    def native_value(self) -> str | None:
        """The notification target, or None."""
        return self._target

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """notify_service and the convention marker."""
        return admin_sensor_attributes(self._target)
