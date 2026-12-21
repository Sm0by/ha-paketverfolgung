"""Sensoren: einer je Paket, dazu zwei Zähler."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .carriers import CARRIER_NAMES
from .const import DOMAIN
from .coordinator import PaketConfigEntry, PaketCoordinator, Parcel
from .models import BERLIN, ParcelStatus

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen, auch für später hinzugefügte Pakete."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            CountSensor(coordinator, "today", lambda p: p.due_today),
            CountSensor(coordinator, "open", lambda p: not p.is_delivered),
        ]
    )
    known: set[str] = set()

    @callback
    def add_new_parcels() -> None:
        current = set(coordinator.data)
        for subentry_id in current - known:
            async_add_entities(
                [ParcelSensor(coordinator, subentry_id)], config_subentry_id=subentry_id
            )
        known.clear()
        known.update(current)

    entry.async_on_unload(coordinator.async_add_listener(add_new_parcels))
    add_new_parcels()


def _summary(parcel: Parcel) -> dict[str, Any]:
    result = parcel.result
    return {
        "name": parcel.name,
        "number": parcel.number,
        "carrier": CARRIER_NAMES.get(parcel.carrier or ""),
        "status": parcel.status,
        "status_text": result.text if result else None,
        "expected_from": result.expected_from if result else None,
        "expected_to": result.expected_to if result else None,
        "url": parcel.url,
    }


class ParcelSensor(CoordinatorEntity[PaketCoordinator], SensorEntity):
    """Status eines Pakets."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "parcel"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [s.value for s in ParcelStatus]
    _unrecorded_attributes = frozenset({"events", "url"})

    def __init__(self, coordinator: PaketCoordinator, subentry_id: str) -> None:
        """Sensor für einen Untereintrag."""
        super().__init__(coordinator)
        self._subentry_id = subentry_id
        parcel = coordinator.data[subentry_id]
        self._attr_unique_id = parcel.number
        self.entity_id = f"sensor.paket_{parcel.number.lower()}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, parcel.number)},
            entry_type=DeviceEntryType.SERVICE,
            name=parcel.name,
            manufacturer=CARRIER_NAMES.get(parcel.carrier or ""),
            configuration_url=parcel.url,
        )

    @property
    def _parcel(self) -> Parcel | None:
        return self.coordinator.data.get(self._subentry_id)

    @property
    def available(self) -> bool:
        """Bei Störungen bleibt der letzte Stand stehen (siehe Attribut error)."""
        return self._parcel is not None

    @property
    def native_value(self) -> str | None:
        """Status."""
        parcel = self._parcel
        return parcel.status.value if parcel and parcel.status else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Einzelheiten zur Sendung."""
        if not (parcel := self._parcel):
            return None
        result = parcel.result
        removal = self.coordinator.removal_time(parcel)
        return {
            "number": parcel.number,
            "carrier": CARRIER_NAMES.get(parcel.carrier or ""),
            "status_text": result.text if result else None,
            "expected_date": result.expected_date if result else None,
            "expected_from": result.expected_from if result else None,
            "expected_to": result.expected_to if result else None,
            "delivered_at": result.delivered_at if result else None,
            "removal_date": removal.astimezone(BERLIN).date() if removal else None,
            "events": [{"time": e.time, "text": e.text} for e in result.events]
            if result
            else [],
            "url": parcel.url,
            "error": parcel.error,
        }


class CountSensor(CoordinatorEntity[PaketCoordinator], SensorEntity):
    """Anzahl der Pakete, auf die eine Bedingung zutrifft."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"parcels"})

    def __init__(
        self,
        coordinator: PaketCoordinator,
        key: str,
        matches: Callable[[Parcel], bool],
    ) -> None:
        """Zähler einrichten."""
        super().__init__(coordinator)
        self._matches = matches
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_device_info = hub_device(coordinator)

    @property
    def _found(self) -> list[Parcel]:
        return [p for p in self.coordinator.data.values() if self._matches(p)]

    @property
    def native_value(self) -> int:
        """Anzahl."""
        return len(self._found)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Die gezählten Pakete, z. B. für eine Markdown-Karte."""
        return {"parcels": [_summary(p) for p in self._found]}


def hub_device(coordinator: PaketCoordinator) -> DeviceInfo:
    """Gerät für alles, was nicht zu einem einzelnen Paket gehört."""
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.config_entry.entry_id)},
        entry_type=DeviceEntryType.SERVICE,
        name="Paketverfolgung",
    )
