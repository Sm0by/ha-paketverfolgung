"""Konstanten der Paketverfolgung."""

from __future__ import annotations

DOMAIN = "paketverfolgung"
SUBENTRY_PARCEL = "parcel"

CONF_CARRIER = "carrier"
CONF_NUMBER = "number"
CONF_POSTCODE = "postcode"
CONF_INTERVAL = "interval"
CONF_KEEP_DAYS = "keep_days"

CARRIER_AUTO = "auto"

DEFAULT_INTERVAL = 30  # Minuten
MIN_INTERVAL = 15
MAX_INTERVAL = 240
DEFAULT_KEEP_DAYS = 3  # 0 = nie automatisch entfernen
MAX_KEEP_DAYS = 60

EVENT_STATUS_CHANGED = "paketverfolgung_status_changed"
MAX_EVENTS = 15

CARD_FILE = "paket-karte.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
