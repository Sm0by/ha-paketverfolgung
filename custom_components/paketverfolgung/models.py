"""Gemeinsames Datenmodell aller Paketdienste (ohne Home-Assistant-Importe)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")


class ParcelStatus(StrEnum):
    """Status, auf den jeder Paketdienst abgebildet wird."""

    NOT_FOUND = "not_found"
    ANNOUNCED = "announced"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    READY_FOR_PICKUP = "ready_for_pickup"
    DELIVERED = "delivered"
    PROBLEM = "problem"
    UNKNOWN = "unknown_status"


def _parse_dt(value: Any) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@dataclass(slots=True)
class TrackingEvent:
    """Ein Eintrag im Sendungsverlauf."""

    time: datetime
    text: str


@dataclass(slots=True)
class TrackingResult:
    """Antwort eines Paketdienstes zu einer Sendung."""

    carrier: str
    status: ParcelStatus
    text: str | None = None
    expected_from: datetime | None = None
    expected_to: datetime | None = None
    delivered_at: datetime | None = None
    events: list[TrackingEvent] = field(default_factory=list)  # neueste zuerst

    @property
    def expected_date(self) -> date | None:
        """Voraussichtlicher Liefertag in deutscher Zeit."""
        moment = self.expected_from or self.expected_to
        return moment.astimezone(BERLIN).date() if moment else None

    def as_dict(self) -> dict[str, Any]:
        """Form für den Speicher von Home Assistant."""

        def iso(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        return {
            "carrier": self.carrier,
            "status": self.status.value,
            "text": self.text,
            "expected_from": iso(self.expected_from),
            "expected_to": iso(self.expected_to),
            "delivered_at": iso(self.delivered_at),
            "events": [{"time": iso(e.time), "text": e.text} for e in self.events],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrackingResult:
        """Gegenstück zu ``as_dict``."""
        return cls(
            carrier=data["carrier"],
            status=ParcelStatus(data["status"]),
            text=data.get("text"),
            expected_from=_parse_dt(data.get("expected_from")),
            expected_to=_parse_dt(data.get("expected_to")),
            delivered_at=_parse_dt(data.get("delivered_at")),
            events=[
                TrackingEvent(datetime.fromisoformat(e["time"]), e["text"])
                for e in data.get("events", [])
            ],
        )
