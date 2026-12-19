"""Tests for the pump program switches and target flows."""

from __future__ import annotations

import copy
import json
from unittest.mock import MagicMock, patch

from botocore.auth import SigV4Auth
from botocore.credentials import Credentials
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pentair_cloud.api import PentairWriteError, set_device_fields
from custom_components.pentair_cloud.const import DOMAIN
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

DEVICE_ID = "PNR08IF31058CF00A1"


def _f(value, name=""):
    return {"value": value, "name": name, "category": "config"}


def _program(number, name, reference, value, exists="1"):
    p = f"zp{number}"
    return {
        f"{p}e2": _f(name, f"Program{number}: name"),
        f"{p}e3": _f(str(reference), f"Program{number}: reference"),
        f"{p}e4": _f(str(value), f"Program{number}: value"),
        f"{p}e10": _f("1", f"Program{number}: enable on/off"),
        f"{p}e13": _f(exists, f"Program{number}: exists"),
    }


FIELDS = {
    "s14": _f("1", "Active program number"),
    "s19": _f("864", "Current motor speed"),
    "d25": _f("1", "Start/stop"),
    "d3": _f("140", "Maximum flow"),
    "d19": _f("20", "Minimum flow"),
    "d2": _f("100", "Maximum speed"),
    "d18": _f("1", "Minimum speed"),
    **_program(1, "Quick Clean", 2, 550),
    **_program(2, "Day", 2, 450),
    **_program(3, "Slow", 2, 200),
    **_program(4, "Super Chlor", 3, 400),
    **_program(5, "Night", 2, 200, exists="0"),
}

DEVICE = {
    "deviceId": DEVICE_ID,
    "deviceType": "IF31",
    "pname": "IntelliFlo/Pro3 VSF",
    "productInfo": {"maker": "Pentair", "nickName": "FigTree Pool"},
    "fields": FIELDS,
}


@pytest.fixture
def client():
    """A mocked pypentair client."""
    with (
        patch("custom_components.pentair_cloud.Pentair") as mock_cls,
        patch(
            "custom_components.pentair_cloud.coordinator.set_device_fields"
        ) as mock_set,
    ):
        instance = mock_cls.return_value
        instance.get_devices.return_value = {"data": [DEVICE]}
        instance.get_device.side_effect = lambda _id: {"data": copy.deepcopy(DEVICE)}
        instance.set_mock = mock_set
        yield instance


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@example.com"},
        unique_id="user@example.com",
        version=1,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities_created(hass: HomeAssistant, client) -> None:
    """A switch per existing program, a target only for flow programs."""
    await _setup(hass)
    reg = er.async_get(hass)
    switches = sorted(
        e.entity_id for e in reg.entities.values() if e.domain == "switch"
    )
    numbers = sorted(e.entity_id for e in reg.entities.values() if e.domain == "number")
    assert switches == [
        "switch.figtree_pool_day_program",
        "switch.figtree_pool_pump",
        "switch.figtree_pool_quick_clean_program",
        "switch.figtree_pool_slow_program",
        "switch.figtree_pool_super_chlor_program",
    ]
    assert numbers == [
        "number.figtree_pool_day_target_flow",
        "number.figtree_pool_quick_clean_target_flow",
        "number.figtree_pool_slow_target_flow",
        "number.figtree_pool_super_chlor_target_speed",
    ]
    # Existing sensors keep their unique ids and are still created
    assert reg.async_get_entity_id("sensor", DOMAIN, f"{DEVICE_ID}-s19")


async def test_state(hass: HomeAssistant, client) -> None:
    """The running program (s14 counts from 0) is on; targets read in GPM."""
    await _setup(hass)
    assert hass.states.get("switch.figtree_pool_day_program").state == "on"
    assert hass.states.get("switch.figtree_pool_slow_program").state == "off"
    day = hass.states.get("number.figtree_pool_day_target_flow")
    assert day.state == "45.0"
    assert day.attributes["min"] == 20
    assert day.attributes["max"] == 140


async def test_turn_on_and_off(hass: HomeAssistant, client) -> None:
    """Start and stop send the same fields as the Pentair Home app."""
    await _setup(hass)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.figtree_pool_slow_program"},
        blocking=True,
    )
    calls = [c.args[2] for c in client.set_mock.call_args_list]
    assert calls == [{"zp3e10": "3"}, {"p2": "99"}]

    client.set_mock.reset_mock()
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.figtree_pool_day_program"},
        blocking=True,
    )
    calls = [c.args[2] for c in client.set_mock.call_args_list]
    assert calls == [{"zp2e10": "2"}, {"p2": "1"}]


async def test_set_target_flow(hass: HomeAssistant, client) -> None:
    """Setting 30 GPM writes 300 (tenths) to the program's value."""
    await _setup(hass)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.figtree_pool_day_target_flow", "value": 30},
        blocking=True,
    )
    client.set_mock.assert_called_once()
    assert client.set_mock.call_args.args[1:] == (DEVICE_ID, {"zp2e4": "300"})


async def test_write_failure_raises(hass: HomeAssistant, client) -> None:
    """A rejected change surfaces as an error in the UI."""
    await _setup(hass)
    client.set_mock.side_effect = PentairWriteError("nope")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": "number.figtree_pool_day_target_flow", "value": 30},
            blocking=True,
        )


def _signing_client():
    c = MagicMock()
    c.id_token = "idtoken"
    c.get_auth.return_value = SigV4Auth(
        Credentials("AKID", "SECRET", "TOKEN"), "execute-api", "us-west-2"
    )
    return c


async def test_set_device_fields_signs_body() -> None:
    """The PUT carries the payload and a SigV4 signature that covers it."""
    response = MagicMock(status_code=200)
    response.json.return_value = {"data": {"code": "set_device_success"}}
    with patch(
        "custom_components.pentair_cloud.api.requests.put", return_value=response
    ) as put:
        set_device_fields(_signing_client(), DEVICE_ID, {"zp2e4": "300"})
    url = put.call_args.args[0]
    kwargs = put.call_args.kwargs
    assert (
        url
        == f"https://api.pentair.cloud/device/device-service/user/device/{DEVICE_ID}"
    )
    assert json.loads(kwargs["data"]) == {"payload": {"zp2e4": "300"}}
    headers = {k.lower(): v for k, v in kwargs["headers"].items()}
    assert headers["x-amz-id-token"] == "idtoken"
    assert headers["authorization"].startswith("AWS4-HMAC-SHA256")
    assert "x-amz-security-token" in headers


async def test_set_device_fields_rejected() -> None:
    """A response without the success code is an error."""
    response = MagicMock(status_code=200)
    response.json.return_value = {"data": {"code": "set_device_failed"}}
    with (
        patch(
            "custom_components.pentair_cloud.api.requests.put", return_value=response
        ),
        pytest.raises(PentairWriteError),
    ):
        set_device_fields(_signing_client(), DEVICE_ID, {"zp2e4": "300"})


async def test_pump_switch(hass: HomeAssistant, client) -> None:
    """The pump switch reads and writes start/stop (d25)."""
    await _setup(hass)
    assert hass.states.get("switch.figtree_pool_pump").state == "on"
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.figtree_pool_pump"},
        blocking=True,
    )
    assert client.set_mock.call_args.args[1:] == (DEVICE_ID, {"d25": "0"})


async def test_program_starts_stopped_pump(hass: HomeAssistant, client) -> None:
    """Starting a program while the pump is stopped starts the pump first."""
    stopped = copy.deepcopy(DEVICE)
    stopped["fields"]["d25"]["value"] = "0"
    client.get_device.side_effect = lambda _id: {"data": copy.deepcopy(stopped)}
    await _setup(hass)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.figtree_pool_slow_program"},
        blocking=True,
    )
    calls = [c.args[2] for c in client.set_mock.call_args_list]
    assert calls == [{"d25": "1"}, {"zp3e10": "3"}, {"p2": "99"}]


async def test_speed_target(hass: HomeAssistant, client) -> None:
    """A speed program's target reads and writes percent x 10."""
    await _setup(hass)
    state = hass.states.get("number.figtree_pool_super_chlor_target_speed")
    assert state.state == "40.0"
    assert state.attributes["unit_of_measurement"] == "%"
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.figtree_pool_super_chlor_target_speed", "value": 35},
        blocking=True,
    )
    assert client.set_mock.call_args.args[1:] == (DEVICE_ID, {"zp4e4": "350"})


async def test_change_survives_stale_poll(hass: HomeAssistant, client) -> None:
    """A change isn't reverted by polls that still report the old value."""
    from custom_components.pentair_cloud import coordinator as coord

    entry = await _setup(hass)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.figtree_pool_day_target_flow", "value": 30},
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.figtree_pool_slow_program"},
        blocking=True,
    )
    device_coordinator = entry.runtime_data.device_coordinators[0]

    # The cloud still reports the old target and program
    await device_coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("number.figtree_pool_day_target_flow").state == "30.0"
    assert hass.states.get("switch.figtree_pool_slow_program").state == "on"
    assert hass.states.get("switch.figtree_pool_day_program").state == "off"

    # Once the cloud reports the change, it is no longer pending
    reported = copy.deepcopy(DEVICE)
    reported["fields"]["zp2e4"]["value"] = "300"
    client.get_device.side_effect = lambda _id: {"data": copy.deepcopy(reported)}
    await device_coordinator.async_refresh()
    assert not device_coordinator.is_pending("zp2e4")

    # A change the cloud never reports is dropped after the timeout
    with patch.object(coord, "monotonic", return_value=1e12):
        await device_coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not device_coordinator.is_pending("s14")
    assert hass.states.get("switch.figtree_pool_day_program").state == "on"


async def test_turn_off_stays_off(hass: HomeAssistant, client) -> None:
    """A program turned off shows off while the cloud catches up."""
    await _setup(hass)
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.figtree_pool_day_program"},
        blocking=True,
    )
    assert hass.states.get("switch.figtree_pool_day_program").state == "off"


async def test_request_live_data(hass: HomeAssistant, client) -> None:
    """The live-data button sends appuse=1 and polls again."""
    await _setup(hass)
    polls = client.get_device.call_count
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.figtree_pool_request_live_data"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert client.set_mock.call_args.args[1:] == (DEVICE_ID, {"appuse": "1"})
    assert client.get_device.call_count > polls
    # Not a setting, so nothing is kept as pending
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    assert not coordinator.device_coordinators[0].is_pending("appuse")


@pytest.mark.parametrize(("raw", "expected"), [("1", "on"), ("0", "off")])
async def test_pump_enabled(hass: HomeAssistant, client, raw, expected) -> None:
    """Pump enabled follows s25, which the cloud sends as "0" or "1"."""
    device = copy.deepcopy(DEVICE)
    device["fields"]["s25"] = _f(raw, "Pump enabled status")
    client.get_devices.return_value = {"data": [device]}
    client.get_device.side_effect = lambda _id: {"data": copy.deepcopy(device)}
    await _setup(hass)
    assert hass.states.get("binary_sensor.figtree_pool_pump_enabled").state == expected


@pytest.mark.parametrize(
    "entity_id", ["switch.figtree_pool_pump", "switch.figtree_pool_day_program"]
)
async def test_no_start_when_disabled_at_pump(
    hass: HomeAssistant, client, entity_id
) -> None:
    """A pump stopped with its own Stop button (s25 = 0) is never started."""
    disabled = copy.deepcopy(DEVICE)
    disabled["fields"]["s25"] = _f("0", "Pump enabled status")
    client.get_devices.return_value = {"data": [disabled]}
    client.get_device.side_effect = lambda _id: {"data": copy.deepcopy(disabled)}
    await _setup(hass)
    with pytest.raises(HomeAssistantError, match="stopped at the pump"):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": entity_id}, blocking=True
        )
    assert not client.set_mock.called


async def test_start_after_app_stop(hass: HomeAssistant, client) -> None:
    """A stop from the app (d25 = 0) also reports s25 = 0 but may be undone."""
    stopped = copy.deepcopy(DEVICE)
    stopped["fields"]["s25"] = _f("0", "Pump enabled status")
    stopped["fields"]["d25"]["value"] = "0"
    client.get_devices.return_value = {"data": [stopped]}
    client.get_device.side_effect = lambda _id: {"data": copy.deepcopy(stopped)}
    await _setup(hass)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.figtree_pool_day_program"}, blocking=True
    )
    calls = [c.args[2] for c in client.set_mock.call_args_list]
    assert calls[0] == {"d25": "1"}
