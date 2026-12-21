"""Abfrage und Zustand aller Pakete."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from types import MappingProxyType
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .carriers import (
    CARRIER_NAMES,
    FETCHERS,
    CarrierError,
    ParcelNotFound,
    candidates,
    track,
    tracking_page,
)
from .const import (
    CARRIER_AUTO,
    CONF_CARRIER,
    CONF_INTERVAL,
    CONF_KEEP_DAYS,
    CONF_NUMBER,
    CONF_POSTCODE,
    DEFAULT_INTERVAL,
    DEFAULT_KEEP_DAYS,
    DOMAIN,
    EVENT_STATUS_CHANGED,
    SUBENTRY_PARCEL,
)
from .models import BERLIN, ParcelStatus, TrackingResult

_LOGGER = logging.getLogger(__name__)
_MAX_PARALLEL = 3

type PaketConfigEntry = ConfigEntry[PaketCoordinator]


@dataclass(slots=True)
class Parcel:
    """Ein verfolgtes Paket mit dem letzten bekannten Stand."""

    number: str
    name: str
    carrier_choice: str = CARRIER_AUTO
    result: TrackingResult | None = None
    not_found: bool = False
    error: str | None = None
    delivered_seen: datetime | None = None  # wann wir die Zustellung bemerkt haben
    checked: bool = field(default=False)

    @property
    def status(self) -> ParcelStatus | None:
        """Aktueller Status; None, solange noch keine Antwort kam."""
        if self.result:
            return self.result.status
        return ParcelStatus.NOT_FOUND if self.not_found else None

    @property
    def carrier(self) -> str | None:
        """Der Paketdienst, sobald er feststeht."""
        if self.result:
            return self.result.carrier
        return None if self.carrier_choice == CARRIER_AUTO else self.carrier_choice

    @property
    def carriers_to_ask(self) -> list[str]:
        """Dienste, die für diese Nummer gefragt werden."""
        if self.carrier:
            return [self.carrier]
        return candidates(self.number) or list(FETCHERS)

    @property
    def url(self) -> str | None:
        """Tracking-Seite des Paketdienstes."""
        return tracking_page(self.carrier, self.number) if self.carrier else None

    @property
    def is_delivered(self) -> bool:
        """Zugestellt, also nicht mehr abzufragen."""
        return self.status is ParcelStatus.DELIVERED

    @property
    def due_today(self) -> bool:
        """Kommt heute an oder ist gerade in Zustellung."""
        if self.result is None or self.status in (
            ParcelStatus.DELIVERED,
            ParcelStatus.READY_FOR_PICKUP,
            ParcelStatus.PROBLEM,
        ):
            return False
        return (
            self.status is ParcelStatus.OUT_FOR_DELIVERY
            or self.result.expected_date == dt_util.now(BERLIN).date()
        )


class PaketCoordinator(DataUpdateCoordinator[dict[str, Parcel]]):
    """Fragt alle offenen Pakete ab. Schlüssel ist die ID des Untereintrags."""

    config_entry: PaketConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PaketConfigEntry) -> None:
        """Coordinator einrichten."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._interval(entry),
        )
        self.parcels: dict[str, Parcel] = {}
        self._session = async_create_clientsession(hass)
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )
        self._saved: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _interval(entry: PaketConfigEntry) -> timedelta:
        return timedelta(minutes=entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL))

    async def _async_setup(self) -> None:
        """Letzten Stand laden, damit ein Neustart keine Meldungen auslöst."""
        self._saved = await self._store.async_load() or {}

    async def _async_update_data(self) -> dict[str, Parcel]:
        """Regelmäßige Abfrage aller offenen Pakete."""
        async with self._lock:
            self._sync_parcels()
            await self._fetch([p for p in self.parcels.values() if not p.is_delivered])
            self._remove_old_parcels()
            return dict(self.parcels)

    async def async_entry_updated(self) -> None:
        """Pakete oder Optionen wurden geändert: nur Neues abfragen."""
        async with self._lock:
            self.update_interval = self._interval(self.config_entry)
            self._sync_parcels()
            await self._fetch([p for p in self.parcels.values() if not p.checked])
            self.async_set_updated_data(dict(self.parcels))

    @callback
    def _sync_parcels(self) -> None:
        """Paketliste an die Untereinträge angleichen."""
        parcels: dict[str, Parcel] = {}
        for subentry_id, subentry in self.config_entry.subentries.items():
            if subentry.subentry_type != SUBENTRY_PARCEL:
                continue
            number = subentry.data[CONF_NUMBER]
            choice = subentry.data.get(CONF_CARRIER, CARRIER_AUTO)
            parcel = self.parcels.get(subentry_id)
            if parcel is None:
                parcel = self._restore(number, subentry.title)
                parcel.carrier_choice = choice
                if choice not in (CARRIER_AUTO, parcel.carrier):
                    parcel.result = None
            elif parcel.carrier_choice != choice:
                # Anderer Dienst gewählt: der alte Stand gilt nicht mehr.
                parcel = Parcel(number, subentry.title, choice)
            parcel.name = subentry.title
            parcels[subentry_id] = parcel
        self.parcels = parcels

    def _restore(self, number: str, name: str) -> Parcel:
        saved = self._saved.get(number)
        parcel = Parcel(number, name)
        if saved:
            try:
                parcel.result = TrackingResult.from_dict(saved["result"])
            except KeyError, TypeError, ValueError:
                return parcel
            parcel.delivered_seen = dt_util.parse_datetime(
                saved.get("delivered_seen") or ""
            )
        return parcel

    async def _fetch(self, parcels: list[Parcel]) -> None:
        limit = asyncio.Semaphore(_MAX_PARALLEL)

        async def fetch(parcel: Parcel) -> None:
            async with limit:
                await self._fetch_one(parcel)

        await asyncio.gather(*(fetch(p) for p in parcels))
        self._update_devices()
        self._saved = {
            p.number: {
                "result": p.result.as_dict(),
                "delivered_seen": p.delivered_seen.isoformat()
                if p.delivered_seen
                else None,
            }
            for p in self.parcels.values()
            if p.result
        }
        self._store.async_delay_save(lambda: self._saved, 5)

    async def _fetch_one(self, parcel: Parcel) -> None:
        parcel.checked = True
        old_status = parcel.status
        try:
            result = await track(
                self._session,
                parcel.number,
                self.config_entry.options.get(CONF_POSTCODE) or None,
                parcel.carriers_to_ask,
            )
        except ParcelNotFound:
            # Ein bekanntes Paket behält seinen Stand, wenn der Dienst es löscht.
            parcel.not_found = True
            parcel.error = None
            return
        except CarrierError as err:
            if parcel.error is None:
                _LOGGER.warning(
                    "Paket %s: Abfrage fehlgeschlagen: %s", parcel.name, err
                )
            parcel.error = str(err)
            return
        except Exception:
            # Ein unerwartetes Format darf die anderen Pakete nicht aufhalten.
            if parcel.error is None:
                _LOGGER.exception("Paket %s: Antwort nicht lesbar", parcel.name)
            parcel.error = "Antwort nicht lesbar"
            return
        parcel.result = result
        parcel.not_found = False
        parcel.error = None
        if parcel.is_delivered and parcel.delivered_seen is None:
            parcel.delivered_seen = dt_util.utcnow()
        if old_status is not None and old_status is not parcel.status:
            self._fire_status_changed(parcel, old_status)

    @callback
    def _fire_status_changed(self, parcel: Parcel, old_status: ParcelStatus) -> None:
        result = parcel.result
        assert result is not None
        self.hass.bus.async_fire(
            EVENT_STATUS_CHANGED,
            {
                "number": parcel.number,
                "name": parcel.name,
                "carrier": CARRIER_NAMES[result.carrier],
                "old_status": old_status.value,
                "status": result.status.value,
                "text": result.text,
                "expected_from": result.expected_from.isoformat()
                if result.expected_from
                else None,
                "expected_to": result.expected_to.isoformat()
                if result.expected_to
                else None,
                "url": parcel.url,
            },
        )

    def removal_time(self, parcel: Parcel) -> datetime | None:
        """Ab wann ein zugestelltes Paket entfernt wird; None = gar nicht."""
        keep_days = self.config_entry.options.get(CONF_KEEP_DAYS, DEFAULT_KEEP_DAYS)
        if not (keep_days and parcel.is_delivered and parcel.delivered_seen):
            return None
        return parcel.delivered_seen + timedelta(days=keep_days)

    @callback
    def _remove_old_parcels(self) -> None:
        """Zugestellte Pakete nach der eingestellten Frist entfernen."""
        now = dt_util.utcnow()
        for subentry_id, parcel in list(self.parcels.items()):
            removal = self.removal_time(parcel)
            if removal and removal < now:
                del self.parcels[subentry_id]
                self.hass.config_entries.async_remove_subentry(
                    self.config_entry, subentry_id
                )

    @callback
    def _update_devices(self) -> None:
        """Name, Paketdienst und Link am Gerät nachziehen."""
        registry = dr.async_get(self.hass)
        for parcel in self.parcels.values():
            device = registry.async_get_device_by_identifier(
                (DOMAIN, parcel.number), self.config_entry.entry_id
            )
            if device:
                registry.async_update_device(
                    device.id,
                    name=parcel.name,
                    manufacturer=CARRIER_NAMES.get(parcel.carrier or ""),
                    configuration_url=parcel.url,
                )


@callback
def async_add_parcel(
    hass: HomeAssistant,
    entry: PaketConfigEntry,
    number: str,
    name: str | None = None,
    carrier: str = CARRIER_AUTO,
) -> None:
    """Paket als Untereintrag anlegen (für Aktion und Textfeld)."""
    hass.config_entries.async_add_subentry(
        entry,
        ConfigSubentry(
            data=MappingProxyType({CONF_NUMBER: number, CONF_CARRIER: carrier}),
            subentry_type=SUBENTRY_PARCEL,
            title=name or default_name(number),
            unique_id=number,
        ),
    )


def default_name(number: str) -> str:
    """Name eines Pakets, für das keiner angegeben wurde."""
    return f"Paket {number[-4:]}"


def find_parcel(entry: PaketConfigEntry, number: str) -> ConfigSubentry | None:
    """Untereintrag zu einer Sendungsnummer."""
    return next((s for s in entry.subentries.values() if s.unique_id == number), None)
