"""Pentair pump program switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PentairConfigEntry
from .coordinator import PentairDeviceDataUpdateCoordinator
from .entity import PentairEntity
from .helpers import get_int_value, get_programs

# zp<n>e10 values the Pentair Home app sends to start and stop a program
PROGRAM_START = "3"
PROGRAM_STOP = "2"
# The app also sets "Last active program" (p2) when it starts or stops one
LAST_PROGRAM_STARTED = "99"


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: PentairConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a switch for each pump program."""
    entities: list[PentairProgramSwitch] = []
    for device_coordinator in config_entry.runtime_data.device_coordinators:
        data = device_coordinator.get_device_data()
        if not data or data.get("deviceType") != "IF31":
            continue
        for number, name in get_programs(data):
            entities.append(
                PentairProgramSwitch(
                    coordinator=device_coordinator,
                    config_entry=config_entry,
                    description=SwitchEntityDescription(
                        key=f"program_{number}", name=f"{name} program"
                    ),
                    device_id=data["deviceId"],
                    program=number,
                )
            )
    async_add_entities(entities)


class PentairProgramSwitch(PentairEntity, SwitchEntity):
    """Runs one of the pump's programs.

    On while the pump is running this program. Turning it on starts the
    program, which replaces whichever program was running; turning it off
    stops the pump. The pump's own schedule still starts programs at their
    set times.
    """

    def __init__(
        self,
        coordinator: PentairDeviceDataUpdateCoordinator,
        config_entry: PentairConfigEntry,
        description: SwitchEntityDescription,
        device_id: str,
        program: int,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, config_entry, description, device_id)
        self._program = program

    @property
    def is_on(self) -> bool | None:
        """Return True while the pump is running this program."""
        if not isinstance(data := self.get_device(), dict):
            return None
        # s14 (active program number) counts from zero
        active = get_int_value("s14", data)
        speed = get_int_value("s19", data)
        if active is None:
            return None
        return active + 1 == self._program and bool(speed)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the program."""
        await self.coordinator.async_set_fields(
            {f"zp{self._program}e10": PROGRAM_START}
        )
        await self.coordinator.async_set_fields({"p2": LAST_PROGRAM_STARTED})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the program."""
        await self.coordinator.async_set_fields({f"zp{self._program}e10": PROGRAM_STOP})
        await self.coordinator.async_set_fields({"p2": str(self._program - 1)})
