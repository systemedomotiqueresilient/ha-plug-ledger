"""Runtime: follows the measurement sources and feeds the ledger."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    EVENT_HOMEASSISTANT_STOP,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_entity_registry_updated_event,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.util import dt as dt_util

from .admin_phone import CONF_ADMIN_NOTIFY_TARGET, async_notify_admin
from .const import (
    CONF_BILLS,
    CONF_HOST_ENTITY,
    CONF_HOST_NAME,
    CONF_LAST_READING,
    CONF_NEXT_READING,
    CONF_SOURCE_ENTITY,
    CONF_SOURCE_NAME,
    CONF_TARIFFS,
    DOMAIN,
    ISSUE_READING_DUE,
    ISSUE_SOURCE_MISSING,
    SIGNAL_UPDATE,
    SOURCE_HOST,
    SUBENTRY_SOURCE,
)
from .ledger import Ledger
from .periods import Context
from .tariff import TariffSchedule

_LOGGER = logging.getLogger(__name__)

UNIT_FACTORS = {
    UnitOfEnergy.WATT_HOUR: 0.001,
    UnitOfEnergy.KILO_WATT_HOUR: 1.0,
    UnitOfEnergy.MEGA_WATT_HOUR: 1000.0,
}


@dataclass(frozen=True)
class Source:
    """A measurement source: the HA host, or one subentry.

    `meter` is what is stored: the entity registry id (stable when the entity
    is renamed), or the entity id for an entity without unique id.
    `entity_id` is the current entity id, None when the meter cannot be found.
    """

    source_id: str
    meter: str
    entity_id: str | None
    name: str
    subentry_id: str | None = None


def stable_id(hass: HomeAssistant, entity_id: str) -> str:
    """Registry id of an entity, or its entity id when it is not in the registry."""
    entry = er.async_get(hass).async_get(entity_id)
    return entry.id if entry else entity_id


def resolve(hass: HomeAssistant, meter: str) -> str | None:
    """Current entity id of a stored meter (registry id or entity id)."""
    return er.async_resolve_entity_id(er.async_get(hass), meter)


def energy_kwh(state: State | None) -> float | None:
    """Meter value of a state in kWh, or None when it cannot be used."""
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    factor = UNIT_FACTORS.get(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT))
    if factor is None:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    if value < 0:
        return None
    return value * factor


def sources_of(hass: HomeAssistant, entry: ConfigEntry) -> list[Source]:
    """The host first, then the subentries."""
    host = entry.data[CONF_HOST_ENTITY]
    sources = [Source(SOURCE_HOST, host, resolve(hass, host), entry.data[CONF_HOST_NAME])]
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_SOURCE:
            meter = subentry.data[CONF_SOURCE_ENTITY]
            sources.append(
                Source(
                    subentry.subentry_id,
                    meter,
                    resolve(hass, meter),
                    subentry.data[CONF_SOURCE_NAME],
                    subentry.subentry_id,
                )
            )
    return sources


def source_issue_id(source_id: str) -> str:
    """Repair of a source whose sensor cannot be found."""
    return f"{ISSUE_SOURCE_MISSING}_{source_id}"


class PlugLedgerRuntime:
    """Objects living while the config entry is loaded."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, ledger: Ledger) -> None:
        """Read the configuration."""
        self.hass = hass
        self.entry = entry
        self.ledger = ledger
        self.sources = sources_of(hass, entry)
        self.schedule = TariffSchedule(entry.options[CONF_TARIFFS])
        self.bills: list[dict[str, Any]] = list(entry.options.get(CONF_BILLS, []))
        self.last_reading = date.fromisoformat(entry.options[CONF_LAST_READING])
        self.next_reading = date.fromisoformat(entry.options[CONF_NEXT_READING])

    def context(self, now: datetime | None = None) -> Context:
        """Computation context at the current local time."""
        return Context(
            ledger=self.ledger,
            schedule=self.schedule,
            now=dt_util.as_local(now or dt_util.now()),
            last_reading=self.last_reading,
            next_reading=self.next_reading,
        )

    def signal(self, source_id: str) -> str:
        """Dispatcher signal of a source."""
        return SIGNAL_UPDATE.format(f"{self.entry.entry_id}_{source_id}")

    @callback
    def async_start(self) -> None:
        """Listen to the sources, their renames, the midnight change and HA stop."""
        self.ledger.keep_only({source.source_id for source in self.sources})
        self._check_sources()
        by_entity: dict[str, list[Source]] = {}
        for source in self.sources:
            if source.entity_id is None:
                continue
            # Ledgers of 0.1.0 identify the meter by entity id: keep their baseline.
            self.ledger.rename_meter(source.source_id, source.entity_id, source.meter)
            by_entity.setdefault(source.entity_id, []).append(source)
            self._record(source, self.hass.states.get(source.entity_id))

        @callback
        def _changed(event: Event[EventStateChangedData]) -> None:
            for source in by_entity.get(event.data["entity_id"], []):
                if self._record(source, event.data["new_state"]):
                    async_dispatcher_send(self.hass, self.signal(source.source_id))

        @callback
        def _registry_changed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
            """A followed sensor was renamed or removed: start again with its new id."""
            if event.data["action"] == "remove" or "old_entity_id" in event.data:
                self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, list(by_entity), _changed)
        )
        self.entry.async_on_unload(
            async_track_entity_registry_updated_event(self.hass, list(by_entity), _registry_changed)
        )
        self.entry.async_on_unload(
            async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=5)
        )

        async def _stop(_event: Event) -> None:
            await self.ledger.async_save_now()

        self.entry.async_on_unload(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop))
        self.check_reading_date()

    @callback
    def _check_sources(self) -> None:
        """One repair per source whose sensor no longer exists, none otherwise."""
        registry = ir.async_get(self.hass)
        wanted = {
            source_issue_id(source.source_id): source
            for source in self.sources
            if source.entity_id is None
        }
        prefix = f"{ISSUE_SOURCE_MISSING}_"
        for domain, issue_id in list(registry.issues):
            if domain == DOMAIN and issue_id.startswith(prefix) and issue_id not in wanted:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        for issue_id, source in wanted.items():
            _LOGGER.info("Energy sensor of %s not found (%s)", source.name, source.meter)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_SOURCE_MISSING,
                translation_placeholders={"name": source.name},
            )

    def _record(self, source: Source, state: State | None) -> bool:
        value = energy_kwh(state)
        if value is None or state is None:
            return False
        return self.ledger.record(
            source.source_id,
            entity_id=source.meter,
            value_kwh=value,
            moment=state.last_updated,
            ranges=self.schedule.at(dt_util.now().date()).ranges,
            tz=dt_util.get_default_time_zone(),
        )

    @callback
    def _midnight(self, now: datetime) -> None:
        """New day: windows move, old days go, the reading date may be due."""
        self.ledger.prune(dt_util.as_local(now).date())
        self.ledger.schedule_save()
        for source in self.sources:
            async_dispatcher_send(self.hass, self.signal(source.source_id))
        async_dispatcher_send(self.hass, self.signal("contract"))
        self.check_reading_date()

    @callback
    def check_reading_date(self) -> None:
        """Open a repair (and tell the admin once) when the estimated reading date has come."""
        today = dt_util.now().date()
        if today < self.next_reading:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_READING_DUE)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_READING_DUE,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_READING_DUE,
            translation_placeholders={"date": self.next_reading.isoformat()},
            data={"entry_id": self.entry.entry_id},
        )
        if self.ledger.notified_reading == self.next_reading.isoformat():
            return
        self.ledger.notified_reading = self.next_reading.isoformat()
        self.ledger.schedule_save()
        target = self.entry.data.get(CONF_ADMIN_NOTIFY_TARGET)
        if target:
            title, message = reading_due_message(self.hass, self.next_reading)
            self.entry.async_create_background_task(
                self.hass,
                async_notify_admin(self.hass, target, title, message),
                f"{DOMAIN}_reading_due_notification",
            )


def reading_due_message(hass: HomeAssistant, due: date) -> tuple[str, str]:
    """Notification text, in the language of the instance (FR or EN)."""
    if (hass.config.language or "en").startswith("fr"):
        return (
            "Plug Ledger : date de relevé atteinte",
            f"La date de relevé estimée ({due:%d/%m/%Y}) est atteinte. À réception de "
            "la facture, indiquez la date réelle du relevé dans Paramètres → Réparations.",
        )
    return (
        "Plug Ledger: reading date reached",
        f"The estimated meter reading date ({due:%Y-%m-%d}) has come. When the bill "
        "arrives, enter the actual reading date in Settings → Repairs.",
    )


type PlugLedgerConfigEntry = ConfigEntry[PlugLedgerRuntime]
