"""Pentair pump program switches."""

from __future__ import annotations

from time import monotonic
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PentairConfigEntry
from .coordinator import PENDING_TIMEOUT, PentairDeviceDataUpdateCoordinator
from .entity import PentairEntity
from .helpers import get_int_value, get_programs

# zp<n>e10 values the Pentair Home app sends to start and stop a program
PROGRAM_START = "3"
PROGRAM_STOP = "2"
# Pump start/stop (d25): the app's stop button, which also halts the schedule
PUMP_START = "1"
PUMP_STOP = "0"
# The app also sets "Last active program" (p2) when it starts or stops one
LAST_PROGRAM_STARTED = "99"


def _raise_if_disabled_at_pump(data: Any) -> None:
    """Refuse to start a pump that was stopped with its own Stop button.

    That button reports the pump as disabled (s25 = 0) while Start/Stop (d25)
    stays at start. It is used for filter cleaning, when the lid may be open,
    so only the pump's own Start button may run it again. A stop from the app
    or Home Assistant (d25 = 0) also reports s25 = 0, and may be undone here.
    """
    if (
        isinstance(data, dict)
        and get_int_value("s25", data) == 0
        and get_int_value("d25", data) != 0
    ):
        raise HomeAssistantError(
            "The pump was stopped at the pump. Press Start on the pump to run it again."
        )


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: PentairConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the pump switch and a switch for each pump program."""
    entities: list[SwitchEntity] = []
    for device_coordinator in config_entry.runtime_data.device_coordinators:
        data = device_coordinator.get_device_data()
        if not data or data.get("deviceType") != "IF31":
            continue
        entities.append(
            PentairPumpSwitch(
                coordinator=device_coordinator,
                config_entry=config_entry,
                description=SwitchEntityDescription(key="pump", name="Pump"),
                device_id=data["deviceId"],
            )
        )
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
    program, which replaces whichever program was running. Turning it off
    hands the pump back to its schedule, so a program scheduled for now keeps
    it running; use the pump switch to stop it.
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
        # Shown after turning off until the pump reports it (or this expires)
        self._assumed_off_until = 0.0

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
        running = active + 1 == self._program and (
            bool(speed) or self.coordinator.is_pending("s14")
        )
        if running and self._assumed_off_until > monotonic():
            return False
        self._assumed_off_until = 0.0
        return running

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the program, starting the pump first if it was stopped."""
        data = self.get_device()
        _raise_if_disabled_at_pump(data)
        if isinstance(data, dict) and get_int_value("d25", data) == 0:
            await self.coordinator.async_set_fields({"d25": PUMP_START})
        self._assumed_off_until = 0.0
        await self.coordinator.async_set_fields(
            {f"zp{self._program}e10": PROGRAM_START},
            # s14 (active program) counts from zero
            expected={"s14": str(self._program - 1)},
        )
        await self.coordinator.async_set_fields({"p2": LAST_PROGRAM_STARTED})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the program."""
        self._assumed_off_until = monotonic() + PENDING_TIMEOUT
        await self.coordinator.async_set_fields({f"zp{self._program}e10": PROGRAM_STOP})
        await self.coordinator.async_set_fields({"p2": str(self._program - 1)})


class PentairPumpSwitch(PentairEntity, SwitchEntity):
    """Starts and stops the pump, as the Pentair Home app's stop button does.

    Off stops the pump and keeps its schedule from starting programs until it
    is turned back on. Turning a program off instead hands the pump back to
    its schedule, which may keep it running.
    """

    @property
    def is_on(self) -> bool | None:
        """Return True while the pump is enabled."""
        if not isinstance(data := self.get_device(), dict):
            return None
        if (value := get_int_value("d25", data)) is None:
            return None
        return value == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the pump."""
        _raise_if_disabled_at_pump(self.get_device())
        await self.coordinator.async_set_fields({"d25": PUMP_START})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the pump."""
        await self.coordinator.async_set_fields({"d25": PUMP_STOP})
