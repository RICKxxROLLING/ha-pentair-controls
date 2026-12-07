"""Support for Pentair sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.sensor import (
    DOMAIN as SENSOR_DOMAIN,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfMass,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PentairConfigEntry
from .const import DOMAIN, SECRET_FIELDS
from .entity import PentairEntity
from .helpers import (
    IF31_DEVICE_TYPE,
    IF31_READABLE_SENSOR_KEYS,
    convert_timestamp,
    get_field_value,
    get_int_value,
    get_raw_value,
)

_LOGGER = logging.getLogger(__name__)

# Not imported from the recorder, which may not be loaded
RECORDER_DOMAIN = "recorder"

UNIT_MAP = {"kg": UnitOfMass.KILOGRAMS}


@dataclass(frozen=True, kw_only=True)
class PentairSensorEntityDescription(SensorEntityDescription):
    """Pentair sensor entity description."""

    value_fn: Callable[[dict], Any]


def _scaled(key: str, divisor: float) -> Callable[[dict], float | None]:
    """Return a value_fn reading a field's raw number divided by divisor."""

    def _value(data: dict) -> float | None:
        try:
            return round(float(get_raw_value(key, data)) / divisor, 2)
        except (TypeError, ValueError):
            return None

    return _value


def _active_program(data: dict) -> str | None:
    """Return the running program's name, or Stopped / Idle."""
    if get_int_value("d25", data) == 0:
        return "Stopped"
    if not get_int_value("s19", data):
        return "Idle"
    if (index := get_int_value("s14", data)) is None:
        return None
    number = index + 1
    return str(get_raw_value(f"zp{number}e2", data) or f"Program {number}")


# Readable sensors for IntelliFlo3 pumps. Keys that are field codes keep the
# unique ids (and so the entity ids) of the raw sensors they replace.
IF31_SENSORS: tuple[PentairSensorEntityDescription, ...] = (
    PentairSensorEntityDescription(
        key="active_program",
        name="Active program",
        icon="mdi:calendar-clock",
        value_fn=_active_program,
    ),
    PentairSensorEntityDescription(
        key="s26",
        name="Flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        suggested_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_scaled("s26", 10),
    ),
    PentairSensorEntityDescription(
        key="s19",
        name="Motor speed",
        icon="mdi:speedometer",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_scaled("s19", 10),
    ),
    PentairSensorEntityDescription(
        key="s18",
        name="Power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_scaled("s18", 1),
    ),
    PentairSensorEntityDescription(
        key="s17",
        name="Pressure",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.PSI,
        suggested_unit_of_measurement=UnitOfPressure.PSI,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        # psi x 100 (pypentair divides by 10, which reads 10x too high)
        value_fn=_scaled("s17", 100),
    ),
    PentairSensorEntityDescription(
        key="s28",
        name="Program time remaining",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=_scaled("s28", 1),
    ),
    PentairSensorEntityDescription(
        key="s20",
        name="Alarm",
        icon="mdi:alert-circle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: get_raw_value("s20", data),
    ),
    PentairSensorEntityDescription(
        key="s38",
        name="Drive temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_scaled("s38", 10),
    ),
    PentairSensorEntityDescription(
        key="s39",
        name="Power stage temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_scaled("s39", 10),
    ),
    PentairSensorEntityDescription(
        key="s40",
        name="Supply voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_scaled("s40", 100),
    ),
)
assert {d.key for d in IF31_SENSORS} < IF31_READABLE_SENSOR_KEYS


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: PentairConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Pentair sensors using config entry."""
    coordinator = config_entry.runtime_data
    await _async_remove_secret_entities(hass, config_entry)

    entities: list[PentairSensorEntity] = []
    for device_coordinator in coordinator.device_coordinators:
        if data := device_coordinator.get_device_data():
            entities.append(
                PentairSensorEntity(
                    coordinator=device_coordinator,
                    config_entry=config_entry,
                    description=PentairSensorEntityDescription(
                        key="last_report",
                        device_class=SensorDeviceClass.TIMESTAMP,
                        entity_category=EntityCategory.DIAGNOSTIC,
                        translation_key="last_report",
                        value_fn=lambda data: (
                            convert_timestamp(ts)
                            if (ts := data.get("delivered"))
                            else None
                        ),
                    ),
                    device_id=data["deviceId"],
                )
            )
            is_if31 = data.get("deviceType") == IF31_DEVICE_TYPE
            if is_if31:
                entities.extend(
                    PentairSensorEntity(
                        coordinator=device_coordinator,
                        config_entry=config_entry,
                        description=description,
                        device_id=data["deviceId"],
                    )
                    for description in IF31_SENSORS
                    if description.key == "active_program"
                    or description.key in data.get("fields", {})
                )
            for field, field_data in data.get("fields", {}).items():
                if field in SECRET_FIELDS:
                    continue
                if is_if31 and field in IF31_READABLE_SENSOR_KEYS:
                    continue
                if not isinstance(field_data, dict):
                    continue
                unit = UNIT_MAP.get(field_data.get("unit"))
                entity_description = PentairSensorEntityDescription(
                    key=field,
                    name=(field_data.get("name") or field).strip().capitalize(),
                    entity_category=(
                        None
                        if field_data.get("category") == "data"
                        else EntityCategory.DIAGNOSTIC
                    ),
                    native_unit_of_measurement=unit,
                    state_class=SensorStateClass.MEASUREMENT if unit else None,
                    translation_key=field,
                    # IntelliFlo3 raw fields are covered by IF31_SENSORS
                    entity_registry_enabled_default=not is_if31,
                    value_fn=lambda data, field=field: get_field_value(field, data),
                )
                entities.append(
                    PentairSensorEntity(
                        coordinator=device_coordinator,
                        config_entry=config_entry,
                        description=entity_description,
                        device_id=data["deviceId"],
                    )
                )

    if not entities:
        return

    async_add_entities(entities)


async def _async_remove_secret_entities(
    hass: HomeAssistant, config_entry: PentairConfigEntry
) -> None:
    """Remove sensors created for secret fields by earlier versions.

    Checked against the registry rather than the device payload, so they are
    removed even if a device no longer reports the field. Their recorded
    history is purged too, as removing an entity doesn't remove its states.
    """
    entity_registry = er.async_get(hass)
    removed = [
        entry.entity_id
        for entry in er.async_entries_for_config_entry(
            entity_registry, config_entry.entry_id
        )
        if entry.domain == SENSOR_DOMAIN
        and entry.platform == DOMAIN
        and entry.unique_id.rpartition("-")[2] in SECRET_FIELDS
    ]
    for entity_id in removed:
        entity_registry.async_remove(entity_id)

    if not removed:
        return
    if hass.services.has_service(RECORDER_DOMAIN, "purge_entities"):
        _LOGGER.info("Purging recorded history of removed sensors: %s", removed)
        try:
            # Blocking only waits for the recorder to queue the purge
            await hass.services.async_call(
                RECORDER_DOMAIN,
                "purge_entities",
                {ATTR_ENTITY_ID: removed},
                blocking=True,
            )
        except Exception:  # pylint: disable=broad-except
            _LOGGER.warning(
                "Couldn't purge the recorded history of removed sensors that "
                "exposed a security key or password. Purge them with the "
                "recorder.purge_entities action: %s",
                ", ".join(removed),
                exc_info=True,
            )
    else:
        # The registry entries are gone, so a later setup can't retry this
        _LOGGER.warning(
            "Removed sensors that exposed a security key or password, but the "
            "recorder isn't available to purge their history. If they were "
            "recorded, purge them with the recorder.purge_entities action: %s",
            ", ".join(removed),
        )


class PentairSensorEntity(PentairEntity, SensorEntity):
    """Pentair sensor entity."""

    entity_description: PentairSensorEntityDescription

    @property
    def native_value(self) -> str | int | datetime | None:
        """Return the value reported by the sensor."""
        if isinstance(device_data := self.get_device(), dict):
            return self.entity_description.value_fn(device_data)
        return None
