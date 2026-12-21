"""Textfeld, um ein Paket direkt vom Dashboard aus hinzuzufügen."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import validate_new_number
from .coordinator import PaketConfigEntry, async_add_parcel
from .sensor import hub_device

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Textfeld anlegen."""
    async_add_entities([NewParcelText(entry)])


class NewParcelText(TextEntity):
    """Nummer eintippen, Enter drücken: Das Paket wird verfolgt."""

    _attr_has_entity_name = True
    _attr_translation_key = "new_parcel"
    _attr_native_max = 50
    _attr_native_value = ""

    def __init__(self, entry: PaketConfigEntry) -> None:
        """Textfeld einrichten."""
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_new_parcel"
        self._attr_device_info = hub_device(entry.runtime_data)

    async def async_set_value(self, value: str) -> None:
        """Paket anlegen; das Feld bleibt danach leer."""
        if value.strip():
            number = validate_new_number(self._entry, value)
            async_add_parcel(self.hass, self._entry, number)
