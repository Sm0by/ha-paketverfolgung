"""Paketverfolgung für DHL, GLS, Hermes und DPD ohne Konto und API-Key."""

from __future__ import annotations

import hashlib
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .carriers import FETCHERS, is_valid_number, normalize_number
from .const import (
    CARD_FILE,
    CARD_URL,
    CARRIER_AUTO,
    CONF_CARRIER,
    CONF_NUMBER,
    DOMAIN,
)
from .coordinator import (
    PaketConfigEntry,
    PaketCoordinator,
    async_add_parcel,
    find_parcel,
)

PLATFORMS = [Platform.SENSOR, Platform.TEXT]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_ADD_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NUMBER): cv.string,
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional(CONF_CARRIER, default=CARRIER_AUTO): vol.In(
            [CARRIER_AUTO, *FETCHERS]
        ),
    }
)
_REMOVE_SCHEMA = vol.Schema({vol.Required(CONF_NUMBER): cv.string})


def _loaded_entry(hass: HomeAssistant) -> PaketConfigEntry:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="not_loaded"
    )


def validate_new_number(entry: PaketConfigEntry, raw: str) -> str:
    """Nummer für ein neues Paket prüfen und vereinheitlichen."""
    number = normalize_number(raw)
    if not is_valid_number(number):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_number"
        )
    if find_parcel(entry, number):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="already_tracked"
        )
    return number


async def _async_register_card(hass: HomeAssistant) -> None:
    """Dashboard-Karte ausliefern und im Frontend laden."""
    card = Path(__file__).parent / "frontend" / CARD_FILE
    content = await hass.async_add_executor_job(card.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card), cache_headers=False)]
    )
    # Die Prüfsumme sorgt dafür, dass Browser nach einem Update neu laden.
    digest = hashlib.sha256(content).hexdigest()[:8]
    add_extra_js_url(hass, f"{CARD_URL}?v={digest}")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte und Aktionen registrieren."""
    await _async_register_card(hass)

    async def add_parcel(call: ServiceCall) -> None:
        entry = _loaded_entry(hass)
        number = validate_new_number(entry, call.data[CONF_NUMBER])
        async_add_parcel(
            hass,
            entry,
            number,
            (call.data.get(CONF_NAME) or "").strip() or None,
            call.data[CONF_CARRIER],
        )

    async def remove_parcel(call: ServiceCall) -> None:
        entry = _loaded_entry(hass)
        subentry = find_parcel(entry, normalize_number(call.data[CONF_NUMBER]))
        if subentry is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_tracked"
            )
        hass.config_entries.async_remove_subentry(entry, subentry.subentry_id)

    hass.services.async_register(DOMAIN, "add_parcel", add_parcel, _ADD_SCHEMA)
    hass.services.async_register(DOMAIN, "remove_parcel", remove_parcel, _REMOVE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PaketConfigEntry) -> bool:
    """Eintrag laden."""
    coordinator = PaketCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_entry_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _entry_updated(hass: HomeAssistant, entry: PaketConfigEntry) -> None:
    await entry.runtime_data.async_entry_updated()


async def async_unload_entry(hass: HomeAssistant, entry: PaketConfigEntry) -> bool:
    """Eintrag entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PaketConfigEntry) -> None:
    """Gespeicherten Stand löschen, wenn die Integration entfernt wird."""
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
