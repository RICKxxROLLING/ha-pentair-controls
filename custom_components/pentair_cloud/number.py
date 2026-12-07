"""Pentair pump program targets."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE, UnitOfVolumeFlowRate
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PentairConfigEntry
from .coordinator import PentairDeviceDataUpdateCoordinator
from .entity import PentairEntity
from .helpers import REFERENCE_FLOW, REFERENCE_SPEED, get_int_value, get_programs

DEFAULT_MIN_FLOW = 20
DEFAULT_MAX_FLOW = 140
DEFAULT_MIN_SPEED = 1
DEFAULT_MAX_SPEED = 100


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: PentairConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a target for each flow- or speed-controlled pump program."""
    entities: list[PentairProgramTargetNumber] = []
    for device_coordinator in config_entry.runtime_data.device_coordinators:
        data = device_coordinator.get_device_data()
        if not data or data.get("deviceType") != "IF31":
            continue
        # The pump's own limits: whole gallons per minute, and percent
        min_flow = get_int_value("d19", data) or DEFAULT_MIN_FLOW
        max_flow = get_int_value("d3", data) or DEFAULT_MAX_FLOW
        min_speed = get_int_value("d18", data) or DEFAULT_MIN_SPEED
        max_speed = get_int_value("d2", data) or DEFAULT_MAX_SPEED
        for number, name in get_programs(data):
            reference = get_int_value(f"zp{number}e3", data)
            if reference == REFERENCE_FLOW:
                description = NumberEntityDescription(
                    key=f"program_{number}_target_flow",
                    name=f"{name} target flow",
                    native_min_value=min_flow,
                    native_max_value=max_flow,
                    native_step=1,
                    mode=NumberMode.BOX,
                    native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
                )
            elif reference == REFERENCE_SPEED:
                description = NumberEntityDescription(
                    key=f"program_{number}_target_speed",
                    name=f"{name} target speed",
                    native_min_value=min_speed,
                    native_max_value=max_speed,
                    native_step=1,
                    mode=NumberMode.BOX,
                    native_unit_of_measurement=PERCENTAGE,
                )
            else:
                continue
            entities.append(
                PentairProgramTargetNumber(
                    coordinator=device_coordinator,
                    config_entry=config_entry,
                    description=description,
                    device_id=data["deviceId"],
                    program=number,
                )
            )
    async_add_entities(entities)


class PentairProgramTargetNumber(PentairEntity, NumberEntity):
    """The flow or speed a program holds the pump at."""

    def __init__(
        self,
        coordinator: PentairDeviceDataUpdateCoordinator,
        config_entry: PentairConfigEntry,
        description: NumberEntityDescription,
        device_id: str,
        program: int,
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, config_entry, description, device_id)
        self._program = program

    @property
    def native_value(self) -> float | None:
        """Return the program's target, in gallons per minute or percent."""
        if not isinstance(data := self.get_device(), dict):
            return None
        if (value := get_int_value(f"zp{self._program}e4", data)) is None:
            return None
        return value / 10

    async def async_set_native_value(self, value: float) -> None:
        """Set the program's target."""
        await self.coordinator.async_set_fields(
            {f"zp{self._program}e4": str(round(value * 10))}
        )
