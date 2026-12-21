"""Auswertung der Antworten und Erkennung der Nummern."""

from datetime import UTC, date, datetime

import pytest

from custom_components.paketverfolgung import carriers as c
from custom_components.paketverfolgung.models import (
    BERLIN,
    ParcelStatus as S,
    TrackingResult,
)

from . import payloads as p


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("00340123456789012345", ["dhl"]),
        ("RR123456789DE", ["dhl"]),
        ("JJD000390007812345678", ["dhl"]),
        (p.DHL, ["dhl", "gls"]),
        (p.GLS, ["gls"]),
        ("ZABC1234", ["gls"]),
        (p.HERMES, ["hermes", "dpd"]),
        ("H1234567890123456789", ["hermes"]),
        ("1Z999AA10123456784", []),
    ],
)
def test_candidates(number, expected):
    assert c.candidates(number) == expected


def test_normalize_and_validate():
    assert c.normalize_number(" 0034 0123-4567.8901 2345 ") == "00340123456789012345"
    assert c.normalize_number("jjd123") == "JJD123"
    assert c.is_valid_number(p.GLS)
    assert not c.is_valid_number("SCHUHKARTON")
    assert not c.is_valid_number("1234567")


def test_dhl_delivered():
    r = c.parse_dhl(p.dhl(), p.DHL)
    assert r.status is S.DELIVERED
    assert r.delivered_at == datetime(2026, 12, 21, 12, 34, 5, tzinfo=BERLIN)
    assert [e.text for e in r.events] == ["Zustellung erfolgreich.", "Angekündigt."]


@pytest.mark.parametrize(
    ("step", "text", "extra", "expected"),
    [
        (1, "Die Sendung wurde elektronisch angekündigt.", {}, S.ANNOUNCED),
        (3, "In der Region des Empfängers angekommen.", {}, S.IN_TRANSIT),
        (4, "In das Zustellfahrzeug geladen.", {}, S.OUT_FOR_DELIVERY),
        (
            4,
            "Die Sendung liegt in der Filiale zur Abholung bereit.",
            {},
            S.READY_FOR_PICKUP,
        ),
        (3, "Rücksendung", {"ruecksendung": True}, S.PROBLEM),
        (9, "Neu", {}, S.UNKNOWN),
    ],
)
def test_dhl_steps(step, text, extra, expected):
    data = p.dhl(step, False, text, **extra)
    assert c.parse_dhl(data, p.DHL).status is expected


def test_dhl_window():
    window = {
        "zustellzeitfensterVon": "2026-12-22T10:00:00+01:00",
        "zustellzeitfensterBis": "2026-12-22T13:00:00+01:00",
    }
    r = c.parse_dhl(p.dhl(4, False, "Unterwegs", zustellung=window), p.DHL)
    assert r.expected_from.hour == 10
    assert r.expected_to.hour == 13
    assert r.expected_date == date(2026, 12, 22)


def test_dhl_errors():
    with pytest.raises(c.ParcelNotFound):
        c.parse_dhl(p.DHL_NOT_FOUND, p.DHL)
    with pytest.raises(c.ParcelNotFound):  # nur eine fremde Sendung in der Antwort
        c.parse_dhl(p.dhl(), "999999999999")
    with pytest.raises(c.CarrierError):
        c.parse_dhl({"rateLimited": True}, p.DHL)
    with pytest.raises(c.CarrierError):
        c.parse_dhl(None, p.DHL)


def test_gls():
    r = c.parse_gls(p.gls(), p.GLS)
    assert r.status is S.IN_TRANSIT
    assert r.text == "Das Paket ist unterwegs zum Ziel-Paketzentrum."
    assert r.expected_from == datetime(2026, 12, 23, 11, 30, tzinfo=BERLIN)
    assert r.expected_to == datetime(2026, 12, 23, 15, 30, tzinfo=BERLIN)


def test_gls_special_cases():
    assert c.parse_gls(p.gls("DELIVEREDPS"), p.GLS).status is S.READY_FOR_PICKUP
    only_day = c.parse_gls(p.gls(arrival="23.12.2026"), p.GLS)
    assert only_day.expected_date == date(2026, 12, 23)
    assert only_day.expected_to is None
    assert c.parse_gls(p.gls(arrival="99.99.2026"), p.GLS).expected_from is None
    assert c.parse_gls(p.gls("DELIVERED"), p.GLS).expected_from is None
    dummy = p.gls()
    dummy["tuStatus"][0]["progressBar"]["evtNos"] = ["0.0"] * 1000
    with pytest.raises(c.ParcelNotFound):
        c.parse_gls(dummy, p.GLS)


def test_hermes():
    r = c.parse_hermes(p.hermes(), p.HERMES)
    assert r.status is S.IN_TRANSIT  # nicht der später gebuchte Wunschablageort
    assert r.text == "Die Sendung wurde sortiert."
    assert r.expected_from == datetime(2026, 12, 22, 13, 25, tzinfo=UTC)
    assert (
        r.expected_from.hour == 14
    )  # Hermes liefert UTC, angezeigt wird deutsche Zeit
    assert len(r.events) == 3


@pytest.mark.parametrize(
    ("code", "delivered", "expected"),
    [
        ("DELIVERED_NEIGHBOUR", True, S.DELIVERED),
        ("DELIVERED_PARCELSHOP", True, S.READY_FOR_PICKUP),
        ("RETURN_TO_SENDER", False, S.PROBLEM),
        ("OUT_FOR_DELIVERY", False, S.OUT_FOR_DELIVERY),
        ("ETWAS_NEUES", False, S.UNKNOWN),
    ],
)
def test_hermes_status(code, delivered, expected):
    r = c.parse_hermes(p.hermes(code, delivered), p.HERMES)
    assert r.status is expected
    assert (r.delivered_at is not None) is (expected is S.DELIVERED)


def test_dpd():
    now = datetime(2027, 1, 2, 12, tzinfo=BERLIN)
    r = c.parse_dpd(p.DPD, p.HERMES, now)
    assert r.status is S.OUT_FOR_DELIVERY
    assert r.expected_date == date(2027, 1, 2)
    assert r.events[-1].time.date() == date(2026, 12, 29)  # Jahreswechsel
    with pytest.raises(c.ParcelNotFound):
        c.parse_dpd(p.DPD_NOT_FOUND, p.HERMES, now)
    with pytest.raises(c.CarrierError):
        c.parse_dpd("<html>Wartung</html>", p.HERMES, now)


def test_round_trip():
    for r in (c.parse_dhl(p.dhl(), p.DHL), c.parse_gls(p.gls(), p.GLS)):
        assert TrackingResult.from_dict(r.as_dict()) == r
