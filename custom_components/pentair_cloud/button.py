"""Pentair pump buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PentairConfigEntry
from .entity import PentairEntity
from .helpers import IF31_DEVICE_TYPE


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: PentairConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the live-data button for each pump."""
    entities: list[ButtonEntity] = []
    for device_coordinator in config_entry.runtime_data.device_coordinators:
        data = device_coordinator.get_device_data()
        if not data or data.get("deviceType") != IF31_DEVICE_TYPE:
            continue
        entities.append(
            PentairLiveDataButton(
                coordinator=device_coordinator,
                config_entry=config_entry,
                description=ButtonEntityDescription(
                    key="request_live_data",
                    name="Request live data",
                    entity_category=EntityCategory.DIAGNOSTIC,
                ),
                device_id=data["deviceId"],
            )
        )
    async_add_entities(entities)


class PentairLiveDataButton(PentairEntity, ButtonEntity):
    """Asks the pump to report to the cloud as it does while the app is open.

    Left alone, the pump reports only every 20 to 40 minutes. Pressing this
    sends what the Pentair Home app sends when it opens, so the pump reports
    often for a few minutes. An automation can press it to keep data fresh.
    """

    async def async_press(self) -> None:
        """Request live data."""
        await self.coordinator.async_request_live_data()
