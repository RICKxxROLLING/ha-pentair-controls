"""Tests for the readable IntelliFlo3 sensors."""

from __future__ import annotations

import copy
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pentair_cloud.const import DOMAIN
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .test_controls import DEVICE, DEVICE_ID, _f

EXTRA_FIELDS = {
    "s17": _f("2849", "Current pressure"),
    "s18": _f("1136", "Current power"),
    "s26": _f("323", "Current estimated flow"),
    "s28": _f("95", "Remaining time"),
    "s40": _f("24738", "Drive supply voltage"),
    "s27": _f("7", "Status word"),
}


@pytest.fixture
def device():
    """The pump with the extra sensor fields."""
    data = copy.deepcopy(DEVICE)
    data["fields"].update(EXTRA_FIELDS)
    return data


@pytest.fixture
def client(device):
    """A mocked pypentair client."""
    with patch("custom_components.pentair_cloud.Pentair") as mock_cls:
        instance = mock_cls.return_value
        instance.get_devices.return_value = {"data": [device]}
        instance.get_device.side_effect = lambda _id: {"data": copy.deepcopy(device)}
        yield instance


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@example.com"},
        unique_id="user@example.com",
        version=1,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    return entry


async def test_readable_sensors(hass: HomeAssistant, client) -> None:
    """Readable names, units and scaling; entity ids are kept."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    reg = er.async_get(hass)

    def state(key):
        return hass.states.get(
            reg.async_get_entity_id("sensor", DOMAIN, f"{DEVICE_ID}-{key}")
        )

    flow = state("s26")
    assert flow.state == "32.3"
    assert flow.attributes["unit_of_measurement"] == "gal/min"
    assert flow.attributes["friendly_name"] == "FigTree Pool Flow"
    pressure = state("s17")
    assert pressure.state == "28.49"
    assert pressure.attributes["unit_of_measurement"] == "psi"
    assert state("s18").state == "1136.0"
    assert state("s19").state == "86.4"
    assert state("s40").state == "247.38"
    assert state("active_program").state == "Day"


async def test_entity_ids_kept(hass: HomeAssistant, client) -> None:
    """Sensors that replace raw ones keep their entity ids."""
    reg = er.async_get(hass)
    entry = _entry(hass)
    reg.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{DEVICE_ID}-s26",
        config_entry=entry,
        suggested_object_id="figtree_pool_current_estimated_flow",
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flow = hass.states.get("sensor.figtree_pool_current_estimated_flow")
    assert flow.attributes["friendly_name"] == "FigTree Pool Flow"


async def test_active_program_stopped(hass: HomeAssistant, client, device) -> None:
    """A stopped pump reads Stopped."""
    device["fields"]["d25"] = _f("0")
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.figtree_pool_active_program").state == "Stopped"


async def test_raw_fields_disabled(hass: HomeAssistant, client) -> None:
    """Raw fields are disabled, including ones an earlier version enabled."""
    reg = er.async_get(hass)
    entry = _entry(hass)
    old = reg.async_get_or_create(
        "sensor", DOMAIN, f"{DEVICE_ID}-s27", config_entry=entry
    )
    kept = reg.async_get_or_create(
        "sensor", DOMAIN, f"{DEVICE_ID}-s26", config_entry=entry
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.minor_version == 3
    assert (
        reg.async_get(old.entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )
    assert reg.async_get(kept.entity_id).disabled_by is None
    program_name = reg.async_get_entity_id("sensor", DOMAIN, f"{DEVICE_ID}-zp2e2")
    assert (
        reg.async_get(program_name).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )
