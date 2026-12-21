"""Verhalten in Home Assistant."""

from datetime import timedelta
from http import HTTPStatus
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.paketverfolgung.carriers import (
    DHL_URL,
    DPD_URL,
    GLS_URL,
    HERMES_URL,
)
from custom_components.paketverfolgung.const import (
    CARD_URL,
    DOMAIN,
    EVENT_STATUS_CHANGED,
)

from . import payloads as p

NOW = "2026-12-22 09:00:00+01:00"
OPTIONS = {"postcode": "", "interval": 30, "keep_days": 3}


@pytest.fixture(autouse=True)
def _time(freezer: FrozenDateTimeFactory):
    freezer.move_to(NOW)


async def setup(hass, numbers=(), **options):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Paketverfolgung",
        options=OPTIONS | options,
        subentries_data=[
            {
                "data": {"number": n, "carrier": "auto"},
                "subentry_type": "parcel",
                "title": f"Test {n[-3:]}",
                "unique_id": n,
            }
            for n in numbers
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def tick(hass, freezer, **delta):
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def mock_all(aioclient_mock, *, dhl=None, gls=None, hermes=None):
    aioclient_mock.clear_requests()
    aioclient_mock.get(DHL_URL, json=dhl or p.DHL_NOT_FOUND)
    aioclient_mock.get(f"{GLS_URL}/rstt029", json=gls or p.GLS_NOT_FOUND)
    if hermes:
        aioclient_mock.get(f"{HERMES_URL}/{p.HERMES}", json=hermes)
    else:
        aioclient_mock.get(f"{HERMES_URL}/{p.HERMES}", status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(DPD_URL, text=p.DPD_NOT_FOUND)


async def test_setup_flow(hass, aioclient_mock):
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    bad = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"postcode": "123"}
    )
    assert bad["errors"] == {"postcode": "invalid_postcode"}
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"postcode": "10115"}
    )
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["options"] == {"postcode": "10115", "interval": 30, "keep_days": 3}
    await hass.async_block_till_done()
    assert hass.states.get("sensor.paketverfolgung_pakete_heute") or hass.states.get(
        "sensor.paketverfolgung_parcels_today"
    )


async def test_add_parcel_dialog(hass, aioclient_mock):
    mock_all(aioclient_mock, gls=p.gls())
    entry = await setup(hass)
    flow = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "parcel"), context={"source": SOURCE_USER}
    )
    bad = await hass.config_entries.subentries.async_configure(
        flow["flow_id"], {"number": "abc", "carrier": "auto"}
    )
    assert bad["errors"] == {"number": "invalid_number"}
    done = await hass.config_entries.subentries.async_configure(
        flow["flow_id"],
        {"number": "123 456 789 01", "name": "Schuhe", "carrier": "auto"},
    )
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    state = hass.states.get("sensor.paket_12345678901")
    assert state.state == "in_transit"
    assert state.name == "Schuhe"
    assert state.attributes["carrier"] == "GLS"
    assert str(state.attributes["expected_date"]) == "2026-12-23"

    # Umbenennen ändert den Namen, ohne das Paket neu anzulegen.
    subentry_id = next(iter(entry.subentries))
    flow = await entry.start_subentry_reconfigure_flow(hass, subentry_id)
    done = await hass.config_entries.subentries.async_configure(
        flow["flow_id"], {"name": "Stiefel", "carrier": "auto"}
    )
    assert done["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, p.GLS), entry.entry_id
    )
    assert device.name == "Stiefel"
    assert device.manufacturer == "GLS"


async def test_text_field_and_actions(hass, aioclient_mock):
    mock_all(aioclient_mock, hermes=p.hermes())
    entry = await setup(hass)
    field = next(s.entity_id for s in hass.states.async_all("text"))

    async def enter(value):
        await hass.services.async_call(
            "text", "set_value", {"entity_id": field, "value": value}, blocking=True
        )
        await hass.async_block_till_done()

    await enter(p.HERMES)
    assert hass.states.get(f"sensor.paket_{p.HERMES}").state == "in_transit"
    assert hass.states.get(field).state == ""
    with pytest.raises(ServiceValidationError):
        await enter(p.HERMES)

    await hass.services.async_call(
        DOMAIN, "remove_parcel", {"number": p.HERMES}, blocking=True
    )
    await hass.async_block_till_done()
    assert not entry.subentries
    assert hass.states.get(f"sensor.paket_{p.HERMES}") is None
    assert er.async_get(hass).async_get(f"sensor.paket_{p.HERMES}") is None

    await hass.services.async_call(
        DOMAIN, "add_parcel", {"number": p.HERMES, "name": "Buch"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(f"sensor.paket_{p.HERMES}").name == "Buch"


async def test_adding_does_not_poll_other_parcels(hass, aioclient_mock):
    mock_all(aioclient_mock, gls=p.gls(), hermes=p.hermes())
    await setup(hass, [p.GLS])
    aioclient_mock.mock_calls.clear()
    await hass.services.async_call(
        DOMAIN, "add_parcel", {"number": p.HERMES}, blocking=True
    )
    await hass.async_block_till_done()
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [
        f"{HERMES_URL}/{p.HERMES}"
    ]


async def test_counts_and_status_event(hass, aioclient_mock, freezer):
    mock_all(aioclient_mock, gls=p.gls(), hermes=p.hermes())
    await setup(hass, [p.GLS, p.HERMES])
    today, open_ = (
        er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{e.entry_id}_{key}")
        for e in hass.config_entries.async_entries(DOMAIN)
        for key in ("today", "open")
    )
    assert hass.states.get(today).state == "1"  # Hermes kommt am 22.12.
    assert hass.states.get(today).attributes["parcels"][0]["carrier"] == "Hermes"
    assert hass.states.get(open_).state == "2"

    events = async_capture_events(hass, EVENT_STATUS_CHANGED)
    await tick(hass, freezer, minutes=31)
    assert not events
    mock_all(aioclient_mock, gls=p.gls(), hermes=p.hermes("DELIVERED", True))
    await tick(hass, freezer, minutes=31)
    assert len(events) == 1
    assert events[0].data["old_status"] == "in_transit"
    assert events[0].data["status"] == "delivered"
    assert events[0].data["carrier"] == "Hermes"
    assert hass.states.get(today).state == "0"
    assert hass.states.get(open_).state == "1"


async def test_delivered_is_not_polled_and_removed_later(hass, aioclient_mock, freezer):
    mock_all(aioclient_mock, dhl=p.dhl())
    entry = await setup(hass, [p.DHL])
    assert hass.states.get(f"sensor.paket_{p.DHL}").state == "delivered"
    aioclient_mock.mock_calls.clear()
    await tick(hass, freezer, minutes=31)
    assert not aioclient_mock.mock_calls
    assert entry.subentries
    removal = hass.states.get(f"sensor.paket_{p.DHL}").attributes["removal_date"]
    assert str(removal) == "2026-12-25"
    await tick(hass, freezer, days=3)
    assert not entry.subentries
    assert hass.states.get(f"sensor.paket_{p.DHL}") is None


async def test_not_found_then_found(hass, aioclient_mock, freezer):
    mock_all(aioclient_mock)
    entry = await setup(hass, [p.DHL])
    entity_id = f"sensor.paket_{p.DHL}"
    assert hass.states.get(entity_id).state == "not_found"
    assert hass.states.get(entity_id).attributes["carrier"] is None
    events = async_capture_events(hass, EVENT_STATUS_CHANGED)
    mock_all(aioclient_mock, dhl=p.dhl(1, False, "Angekündigt."))
    await tick(hass, freezer, minutes=31)
    assert hass.states.get(entity_id).state == "announced"
    assert events[0].data["old_status"] == "not_found"
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, p.DHL), entry.entry_id
    )
    assert device.manufacturer == "DHL"
    assert p.DHL in device.configuration_url


async def test_outage_keeps_last_state(hass, aioclient_mock, freezer, caplog):
    mock_all(aioclient_mock, gls=p.gls(), hermes=p.hermes())
    await setup(hass, [p.GLS, p.HERMES])
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{GLS_URL}/rstt029", exc=TimeoutError)
    aioclient_mock.get(f"{HERMES_URL}/{p.HERMES}", json=[{"parcelProgress": 5}])
    await tick(hass, freezer, minutes=31)
    await tick(hass, freezer, minutes=31)
    state = hass.states.get(f"sensor.paket_{p.GLS}")
    assert state.state == "in_transit"
    assert "keine Verbindung" in state.attributes["error"]
    assert caplog.text.count("Abfrage fehlgeschlagen") == 1


async def test_postcode_only_for_gls(hass, aioclient_mock):
    mock_all(aioclient_mock, gls=p.gls(), hermes=p.hermes())
    aioclient_mock.get(f"{GLS_URL}/rstt028/{p.GLS}", json=p.GLS_HISTORY)
    await setup(hass, [p.GLS, p.HERMES], postcode="10115")
    state = hass.states.get(f"sensor.paket_{p.GLS}")
    assert state.attributes["events"][0]["text"] == "Im Übergabezentrum"
    assert state.attributes["expected_from"] is not None
    with_postcode = [
        str(c[1]) for c in aioclient_mock.mock_calls if "10115" in str(c[1])
    ]
    assert len(with_postcode) == 1
    assert "gls-group.com" in with_postcode[0]


async def test_wrong_postcode_still_gives_status(hass, aioclient_mock):
    mock_all(aioclient_mock, gls=p.gls())
    aioclient_mock.get(f"{GLS_URL}/rstt028/{p.GLS}", json={"lastError": "E609"})
    await setup(hass, [p.GLS], postcode="10115")
    assert hass.states.get(f"sensor.paket_{p.GLS}").state == "in_transit"


async def test_restart_keeps_state_without_event(
    hass, aioclient_mock, hass_storage, freezer
):
    mock_all(aioclient_mock, gls=p.gls())
    entry = await setup(hass, [p.GLS])
    await tick(hass, freezer, seconds=10)  # verzögertes Speichern abwarten
    assert p.GLS in hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert await hass.config_entries.async_unload(entry.entry_id)

    events = async_capture_events(hass, EVENT_STATUS_CHANGED)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{GLS_URL}/rstt029", exc=TimeoutError)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(f"sensor.paket_{p.GLS}").state == "in_transit"
    assert not events


async def test_options_change_interval(hass, aioclient_mock):
    entry = await setup(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"interval": 60, "keep_days": 0}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(minutes=60)
    assert entry.options["postcode"] == ""


async def test_removal_date_only_when_removal_is_planned(hass, aioclient_mock):
    mock_all(aioclient_mock, dhl=p.dhl(), gls=p.gls())
    await setup(hass, [p.DHL, p.GLS], keep_days=0)
    for number in (p.DHL, p.GLS):
        attributes = hass.states.get(f"sensor.paket_{number}").attributes
        assert attributes["removal_date"] is None


async def test_card_is_served_and_loaded(hass, aioclient_mock):
    await setup(hass)
    (served,) = hass.http.async_register_static_paths.await_args.args[0]
    assert served.url_path == CARD_URL
    source = Path(served.path).read_text(encoding="utf8")
    (url,) = hass.data[DATA_EXTRA_MODULE_URL]
    assert url.startswith(f"{CARD_URL}?v=")
    # Die Karte findet Pakete über diese Namen; sie müssen zusammenpassen.
    assert f'const DOMAIN = "{DOMAIN}"' in source
    for action in ("add_parcel", "remove_parcel"):
        assert f'"{action}"' in source
        assert hass.services.has_service(DOMAIN, action)
