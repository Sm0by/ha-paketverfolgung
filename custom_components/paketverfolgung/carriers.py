"""Abfrage der öffentlichen Sendungsverfolgung von DHL, GLS, Hermes und DPD.

Alle vier Abfragen kommen ohne Konto und ohne API-Key aus. Es sind die
Schnittstellen der jeweiligen Tracking-Webseiten, keine offiziellen APIs. Das
Modul importiert nichts aus Home Assistant und lässt sich allein ausführen
(siehe ``tools/abfrage.py``).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta
import html
import re
from typing import Any

import aiohttp

from .const import MAX_EVENTS
from .models import BERLIN, ParcelStatus, TrackingEvent, TrackingResult

TIMEOUT = aiohttp.ClientTimeout(total=30)

DHL_URL = "https://www.dhl.de/int-verfolgen/data/search"
GLS_URL = "https://gls-group.com/app/service/open/rest/DE/de"
HERMES_URL = "https://api.my-deliveries.de/tnt/v2/shipments/search"
DPD_URL = "https://my.dpd.de/redirect.aspx"


class CarrierError(Exception):
    """Der Paketdienst hat nicht oder nicht verständlich geantwortet."""


class ParcelNotFound(Exception):
    """Der Paketdienst kennt die Nummer nicht."""


# --------------------------------------------------------------------------- #
# Sendungsnummern
# --------------------------------------------------------------------------- #

# Die Reihenfolge ist die Reihenfolge der Abfrage, wenn mehrere Dienste passen.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dhl", re.compile(r"00340\d{15}|\d{12}|JJD[A-Z0-9]{8,30}|[A-Z]{2}\d{9}DE")),
    ("gls", re.compile(r"\d{11,12}|(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{8}")),
    ("hermes", re.compile(r"H\d{19}|\d{14}")),
    ("dpd", re.compile(r"\d{14}")),
)


def normalize_number(raw: str) -> str:
    """Leerzeichen und Trennzeichen entfernen, Buchstaben groß."""
    return re.sub(r"[\s.\-/]", "", raw).upper()


def is_valid_number(number: str) -> bool:
    """Grobe Prüfung: 8 bis 34 Buchstaben und Ziffern, darunter eine Ziffer."""
    return re.fullmatch(r"(?=.*\d)[A-Z0-9]{8,34}", number) is not None


def candidates(number: str) -> list[str]:
    """Paketdienste, zu denen das Format der Nummer passt."""
    return [carrier for carrier, pattern in _PATTERNS if pattern.fullmatch(number)]


# --------------------------------------------------------------------------- #
# Hilfsfunktionen
# --------------------------------------------------------------------------- #


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    """Anzeigetext ohne HTML und doppelte Leerzeichen."""
    if not isinstance(value, str):
        return None
    plain = html.unescape(re.sub(r"<[^>]+>", " ", value))
    return " ".join(plain.split()) or None


def _moment(value: Any) -> datetime | None:
    """ISO-Zeitstempel in deutscher Zeit (so sind auch Angaben ohne Zeitzone gemeint)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=BERLIN)
    return parsed.astimezone(BERLIN)


def _newest_first(events: list[TrackingEvent]) -> list[TrackingEvent]:
    return sorted(events, key=lambda e: e.time, reverse=True)[:MAX_EVENTS]


async def _get_json(
    session: aiohttp.ClientSession, url: str, **kwargs: Any
) -> tuple[int, Any]:
    """(HTTP-Status, JSON oder None)."""
    try:
        async with session.get(
            url, timeout=TIMEOUT, allow_redirects=False, **kwargs
        ) as resp:
            try:
                return resp.status, await resp.json(content_type=None)
            except ValueError:
                return resp.status, None
    except (TimeoutError, aiohttp.ClientError) as err:
        raise CarrierError(f"keine Verbindung ({type(err).__name__})") from err


# --------------------------------------------------------------------------- #
# DHL
# --------------------------------------------------------------------------- #

_DHL_PICKUP = re.compile(
    r"zur\s+abholung\s+bereit|abholbereit|kann\s.*abgeholt\s+werden", re.IGNORECASE
)
_DHL_STEPS = {
    0: ParcelStatus.ANNOUNCED,
    1: ParcelStatus.ANNOUNCED,
    2: ParcelStatus.IN_TRANSIT,
    3: ParcelStatus.IN_TRANSIT,
    4: ParcelStatus.OUT_FOR_DELIVERY,
    5: ParcelStatus.DELIVERED,
}


def parse_dhl(data: Any, number: str) -> TrackingResult:
    """Antwort von dhl.de auswerten."""
    if not isinstance(data, dict):
        raise CarrierError("unerwartete Antwort")
    if data.get("rateLimited"):
        raise CarrierError("zu viele Abfragen")
    # Die Antwort kann weitere Sendungen enthalten, nur die gefragte zählt.
    parcel = next(
        (
            s
            for s in _dicts(data.get("sendungen"))
            if str(s.get("id")).upper() == number
        ),
        None,
    )
    if parcel is None or _dict(parcel.get("sendungNichtGefunden")).get(
        "keineDatenVerfuegbar"
    ):
        raise ParcelNotFound(number)
    details = _dict(parcel.get("sendungsdetails"))
    history = _dict(details.get("sendungsverlauf"))
    events = _newest_first(
        [
            TrackingEvent(when, text)
            for e in _dicts(history.get("events"))
            if (when := _moment(e.get("datum"))) and (text := _text(e.get("status")))
        ]
    )
    text = _text(history.get("status")) or (events[0].text if events else None)
    if not events and text is None:
        raise ParcelNotFound(number)

    step = history.get("fortschritt")
    status = _DHL_STEPS.get(step, ParcelStatus.UNKNOWN)
    if history.get("maximalFortschritt") not in (None, 5) and step:
        # Briefe haben eine kürzere Leiter, deren Ende keine Zustellung bestätigt.
        status = ParcelStatus.IN_TRANSIT
    if details.get("ruecksendung") is True:
        status = ParcelStatus.PROBLEM
    elif details.get("istZugestellt") is True:
        status = ParcelStatus.DELIVERED
    elif status is not ParcelStatus.ANNOUNCED and _DHL_PICKUP.search(
        " ".join(filter(None, (text, events[0].text if events else None)))
    ):
        status = ParcelStatus.READY_FOR_PICKUP
    delivered = status is ParcelStatus.DELIVERED

    delivery = _dict(details.get("zustellung"))
    return TrackingResult(
        carrier="dhl",
        status=status,
        text=text,
        expected_from=None
        if delivered
        else _moment(delivery.get("zustellzeitfensterVon")),
        expected_to=None
        if delivered
        else _moment(delivery.get("zustellzeitfensterBis")),
        delivered_at=(
            _moment(history.get("datumAktuellerStatus"))
            or (events[0].time if events else None)
        )
        if delivered
        else None,
        events=events,
    )


async def fetch_dhl(
    session: aiohttp.ClientSession, number: str, postcode: str | None
) -> TrackingResult:
    """DHL Paket. Antwortet nur auf Anfragen aus Deutschland."""
    status, data = await _get_json(
        session,
        DHL_URL,
        params={
            "piececode": number,
            "noRedirect": "true",
            "language": "de",
            "cid": "app",
        },
        headers={"Accept": "application/json"},
    )
    if status != 200:
        raise CarrierError(f"HTTP {status}")
    return parse_dhl(data, number)


# --------------------------------------------------------------------------- #
# GLS
# --------------------------------------------------------------------------- #

_GLS_STATUS = {
    "PREADVICE": ParcelStatus.ANNOUNCED,
    "PROCESSING": ParcelStatus.IN_TRANSIT,
    "INTRANSIT": ParcelStatus.IN_TRANSIT,
    "MULTIPACK": ParcelStatus.IN_TRANSIT,
    "INWAREHOUSE": ParcelStatus.IN_TRANSIT,
    "INDELIVERY": ParcelStatus.OUT_FOR_DELIVERY,
    "DELIVEREDPS": ParcelStatus.READY_FOR_PICKUP,
    "INPICKUP": ParcelStatus.READY_FOR_PICKUP,
    "DELIVERED": ParcelStatus.DELIVERED,
    "NOTDELIVERED": ParcelStatus.PROBLEM,
    "NOTPICKEDUP": ParcelStatus.PROBLEM,
    "RETURNED": ParcelStatus.PROBLEM,
    "CANCELLED": ParcelStatus.PROBLEM,
}
_GLS_NOT_FOUND = {"E000", "E206", "E800", "E801"}
_GLS_WRONG_POSTCODE = "E609"
_GLS_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_GLS_WINDOW = re.compile(r"(\d{1,2}):(\d{2})\s*(?:-|–|bis)\s*(\d{1,2}):(\d{2})")


def _gls_window(value: Any) -> tuple[datetime | None, datetime | None]:
    """Zustellfenster aus Text wie "23.12.2026, 11:30 - 15:30"."""
    if not isinstance(value, str) or not (day := _GLS_DATE.search(value)):
        return None, None
    try:
        start = datetime(int(day[3]), int(day[2]), int(day[1]), tzinfo=BERLIN)
        if not (window := _GLS_WINDOW.search(value)):
            return start, None
        return (
            datetime.combine(start, time(int(window[1]), int(window[2])), BERLIN),
            datetime.combine(start, time(int(window[3]), int(window[4])), BERLIN),
        )
    except ValueError:
        return None, None


def parse_gls(data: Any, number: str) -> TrackingResult:
    """Antwort von gls-group.com auswerten (mit oder ohne PLZ abgefragt)."""
    if not isinstance(data, dict):
        raise CarrierError("unerwartete Antwort")
    parcel = data
    if "tuStatus" in data:
        found = _dicts(data["tuStatus"])
        if not found:
            raise ParcelNotFound(number)
        parcel = found[0]
    progress = _dict(parcel.get("progressBar"))
    if not progress:
        raise CarrierError("Antwort ohne Status")
    if len(progress.get("evtNos") or []) > 50:
        # Für manche ungültige Nummern liefert GLS ein Musterpaket mit allen Codes.
        raise ParcelNotFound(number)

    events = _newest_first(
        [
            TrackingEvent(when, text)
            for e in _dicts(parcel.get("history"))
            if (when := _moment(f"{e.get('date')}T{e.get('time')}"))
            and (text := _text(e.get("evtDscr")))
        ]
    )
    step = next(
        (
            text
            for s in _dicts(progress.get("statusBar"))
            if s.get("imageStatus") == "CURRENT"
            and (text := _text(s.get("statusText")))
        ),
        None,
    )
    status = _GLS_STATUS.get(progress.get("statusInfo"), ParcelStatus.UNKNOWN)
    if progress.get("retourFlag") is True:
        status = ParcelStatus.PROBLEM
    delivered = status is ParcelStatus.DELIVERED
    start, end = _gls_window(_dict(parcel.get("arrivalTime")).get("value"))
    return TrackingResult(
        carrier="gls",
        status=status,
        text=step or _text(progress.get("statusText")),
        expected_from=None if delivered else start,
        expected_to=None if delivered else end,
        delivered_at=events[0].time if delivered and events else None,
        events=events,
    )


async def fetch_gls(
    session: aiohttp.ClientSession, number: str, postcode: str | None
) -> TrackingResult:
    """GLS. Mit passender PLZ kommt zusätzlich der Verlauf.

    Das Zustellfenster steht dagegen in der Abfrage ohne PLZ, deshalb werden
    beide Antworten zusammengeführt.
    """
    # Auf Karten und in Mails steht eine zwölfte Ziffer, die nur Prüfziffer ist.
    short = number[:11] if re.fullmatch(r"\d{12}", number) else number
    headers = {"Accept": "application/json"}

    async def ask(path: str, params: dict[str, str]) -> TrackingResult | None:
        status, data = await _get_json(
            session, f"{GLS_URL}/{path}", params=params, headers=headers
        )
        error = _dict(data).get("lastError")
        if error == _GLS_WRONG_POSTCODE:
            return None
        if error in _GLS_NOT_FOUND or status == 404:
            raise ParcelNotFound(number)
        if status != 200:
            raise CarrierError(f"HTTP {status}")
        return parse_gls(data, number)

    # Hier mit allen Ziffern fragen: GLS prüft dabei die Prüfziffer, und eine
    # zwölfstellige DHL-Nummer wird nicht für ein fremdes GLS-Paket gehalten.
    result = await ask("rstt029", {"match": number, "type": "", "caller": "witt002"})
    if result is None:
        raise ParcelNotFound(number)
    if postcode:
        try:
            detailed = await ask(
                f"rstt028/{short}",
                {"caller": "witt002", "tuOwnerCode": "", "postalCode": postcode},
            )
        except CarrierError, ParcelNotFound:
            detailed = None  # der Verlauf ist nur eine Zugabe
        if detailed:
            result.events = detailed.events
            result.delivered_at = detailed.delivered_at
    return result


# --------------------------------------------------------------------------- #
# Hermes
# --------------------------------------------------------------------------- #

_HERMES_STATUS = {
    "ANNOUNCED": ParcelStatus.ANNOUNCED,
    "ORDER_INFO_RECEIVED": ParcelStatus.ANNOUNCED,
    "PREANNOUNCED": ParcelStatus.ANNOUNCED,
    "PARCELSHOP_DROP_OFF": ParcelStatus.IN_TRANSIT,
    "PARCELSHOP_COLLECTED_BY_DRIVER": ParcelStatus.IN_TRANSIT,
    "SHIPMENT_PICKED_UP": ParcelStatus.IN_TRANSIT,
    "TAKEN_OVER_BY_HERMES": ParcelStatus.IN_TRANSIT,
    "HANDED_OVER_TO_HERMES": ParcelStatus.IN_TRANSIT,
    "IN_TRANSIT": ParcelStatus.IN_TRANSIT,
    "SORTED": ParcelStatus.IN_TRANSIT,
    "ARRIVED_AT_DEPOT": ParcelStatus.IN_TRANSIT,
    "ARRIVED_IN_DESTINATION_REGION": ParcelStatus.IN_TRANSIT,
    "ARRIVED_AT_DELIVERY_DEPOT": ParcelStatus.IN_TRANSIT,
    "DELIVERY_TOUR_STARTED": ParcelStatus.OUT_FOR_DELIVERY,
    "OUT_FOR_DELIVERY": ParcelStatus.OUT_FOR_DELIVERY,
    "NEXT_STOP": ParcelStatus.OUT_FOR_DELIVERY,
    "PARCELSHOP_ITEMS_FOR_COLLECTION": ParcelStatus.READY_FOR_PICKUP,
    "READY_FOR_COLLECTION": ParcelStatus.READY_FOR_PICKUP,
    "DELIVERED_PARCELSHOP": ParcelStatus.READY_FOR_PICKUP,
    "PICKED_UP_BY_RECIPIENT": ParcelStatus.DELIVERED,
    "COLLECTED": ParcelStatus.DELIVERED,
    "NOT_DELIVERABLE": ParcelStatus.PROBLEM,
    "UNKNOWN_WHEREABOUTS": ParcelStatus.PROBLEM,
}


def _hermes_status(code: str) -> ParcelStatus:
    if code in _HERMES_STATUS:
        return _HERMES_STATUS[code]
    if code.startswith("DELIVERED"):
        return ParcelStatus.DELIVERED
    if code.startswith("RETURN"):
        return ParcelStatus.PROBLEM
    return ParcelStatus.UNKNOWN


def parse_hermes(data: Any, number: str) -> TrackingResult:
    """Antwort der Hermes-Sendungsverfolgung auswerten."""
    if not isinstance(data, list):
        raise CarrierError("unerwartete Antwort")
    if not (parcels := _dicts(data)):
        raise ParcelNotFound(number)
    parcel = parcels[0]
    progress = [
        (when, code, _text(e.get("historyText")) or code)
        for e in _dicts(parcel.get("parcelProgress"))
        if (when := _moment(e.get("timestamp"))) and (code := e.get("parcelStatus"))
    ]
    progress.sort(key=lambda p: p[0], reverse=True)
    # Ein gebuchter Wunschablageort (EDL_…) sagt nichts über den Standort.
    current = next((p for p in progress if not p[1].startswith("EDL_")), None)
    status = _hermes_status(current[1]) if current else ParcelStatus.UNKNOWN

    flags = _dict(parcel.get("parcelAttributes"))
    if flags.get("delivered") is True and status is not ParcelStatus.READY_FOR_PICKUP:
        status = ParcelStatus.DELIVERED
    delivered = status is ParcelStatus.DELIVERED
    forecast = {} if delivered else _dict(parcel.get("forecast"))
    return TrackingResult(
        carrier="hermes",
        status=status,
        text=current[2] if current else None,
        expected_from=_moment(forecast.get("deliveryTimeFromUTC")),
        expected_to=_moment(forecast.get("deliveryTimeToUTC")),
        delivered_at=current[0] if delivered and current else None,
        events=[TrackingEvent(when, text) for when, _, text in progress][:MAX_EVENTS],
    )


async def fetch_hermes(
    session: aiohttp.ClientSession, number: str, postcode: str | None
) -> TrackingResult:
    """Hermes Germany."""
    status, data = await _get_json(
        session,
        f"{HERMES_URL}/{number}",
        headers={"Accept": "application/json", "X-Language": "de"},
    )
    if status in (400, 404):
        raise ParcelNotFound(number)
    if status != 200:
        raise CarrierError(f"HTTP {status}")
    return parse_hermes(data, number)


# --------------------------------------------------------------------------- #
# DPD
# --------------------------------------------------------------------------- #

_DPD_PREFIX = "ContentPlaceHolder1_"
_DPD_STEPS = (
    ("Start", ParcelStatus.ANNOUNCED, "Paketinfo an DPD übergeben"),
    ("OnTheRoad", ParcelStatus.IN_TRANSIT, "Paket unterwegs"),
    ("DeliveryDepot", ParcelStatus.IN_TRANSIT, "Paket im Paketzustellzentrum"),
    ("CarLoad", ParcelStatus.OUT_FOR_DELIVERY, "Paket in Zustellung"),
    ("Delivered", ParcelStatus.DELIVERED, "Paket zugestellt"),
)


def _dpd_field(page: str, name: str) -> str | None:
    match = re.search(rf'id="{_DPD_PREFIX}{re.escape(name)}"[^>]*>([^<]*)<', page)
    return _text(match[1]) if match else None


def _dpd_day(value: str | None, now: datetime) -> datetime | None:
    """ "29.09." ohne Jahr: ein Tag weit in der Zukunft gehört ins Vorjahr."""
    if not (match := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.", value or "")):
        return None
    try:
        day = datetime(now.year, int(match[2]), int(match[1]), tzinfo=BERLIN)
        return day.replace(year=now.year - 1) if day > now + timedelta(days=7) else day
    except ValueError:
        return None


def parse_dpd(page: str, number: str, now: datetime) -> TrackingResult:
    """Tracking-Seite von my.dpd.de auswerten (Status und Tag je Etappe)."""
    if f"{_DPD_PREFIX}repParcelList_labParcelNo_0" not in page:
        if f"{_DPD_PREFIX}labUnknowParcelHead" in page:
            raise ParcelNotFound(number)
        raise CarrierError("unerwartete Seite")
    reached = [
        (day, status, text)
        for key, status, text in _DPD_STEPS
        if (day := _dpd_day(_dpd_field(page, f"labStatus{key}Date"), now))
    ]
    text = _dpd_field(page, "repParcelList_labDeliveryStatus_0")
    status = reached[-1][1] if reached else ParcelStatus.UNKNOWN
    if status is not ParcelStatus.DELIVERED and re.search(
        r"paketshop|abhol", text or "", re.IGNORECASE
    ):
        status = ParcelStatus.READY_FOR_PICKUP
    return TrackingResult(
        carrier="dpd",
        status=status,
        text=text or (reached[-1][2] if reached else None),
        expected_from=reached[-1][0]
        if status is ParcelStatus.OUT_FOR_DELIVERY
        else None,
        delivered_at=reached[-1][0] if status is ParcelStatus.DELIVERED else None,
        events=[TrackingEvent(day, label) for day, _, label in reversed(reached)],
    )


async def fetch_dpd(
    session: aiohttp.ClientSession, number: str, postcode: str | None
) -> TrackingResult:
    """DPD Deutschland. Ort und Zeitfenster stünden hinter einem Captcha."""
    try:
        async with session.get(
            DPD_URL, params={"action": "12", "parcelno": number}, timeout=TIMEOUT
        ) as resp:
            if resp.status != 200:
                raise CarrierError(f"HTTP {resp.status}")
            page = await resp.text(errors="replace")
    except (TimeoutError, aiohttp.ClientError) as err:
        raise CarrierError(f"keine Verbindung ({type(err).__name__})") from err
    return parse_dpd(page, number, datetime.now(BERLIN))


# --------------------------------------------------------------------------- #
# Übersicht
# --------------------------------------------------------------------------- #

type Fetcher = Callable[
    [aiohttp.ClientSession, str, str | None], Awaitable[TrackingResult]
]

FETCHERS: dict[str, Fetcher] = {
    "dhl": fetch_dhl,
    "gls": fetch_gls,
    "hermes": fetch_hermes,
    "dpd": fetch_dpd,
}
CARRIER_NAMES = {"dhl": "DHL", "gls": "GLS", "hermes": "Hermes", "dpd": "DPD"}
_PAGES = {
    "dhl": "https://www.dhl.de/de/privatkunden/pakete-empfangen/verfolgen.html?piececode={}",
    "gls": "https://www.gls-pakete.de/sendungsverfolgung?match={}",
    "hermes": "https://www.myhermes.de/empfangen/sendungsverfolgung/sendungsinformation#{}",
    "dpd": "https://tracking.dpd.de/status/de_DE/parcel/{}",
}


def tracking_page(carrier: str, number: str) -> str:
    """Adresse der Tracking-Seite für den Browser."""
    return _PAGES[carrier].format(number)


async def track(
    session: aiohttp.ClientSession,
    number: str,
    postcode: str | None,
    carriers: list[str],
) -> TrackingResult:
    """Die Dienste der Reihe nach fragen, bis einer die Sendung kennt."""
    error: CarrierError | None = None
    for carrier in carriers:
        try:
            return await FETCHERS[carrier](session, number, postcode)
        except ParcelNotFound:
            continue
        except CarrierError as err:
            error = CarrierError(f"{CARRIER_NAMES[carrier]}: {err}")
    if error:
        raise error  # „nicht gefunden“ wäre voreilig, solange ein Dienst ausfällt
    raise ParcelNotFound(number)
