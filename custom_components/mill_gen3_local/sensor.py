"""Sensors for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import MillConfigEntry
from .entity import MillEntity


def _from_local_minutes(value: Any) -> datetime | None:
    """Mill local unix minutes -> aware datetime. 0 = not set."""
    if not value:
        return None
    naive = datetime.fromtimestamp(int(value) * 60, tz=timezone.utc).replace(tzinfo=None)
    return naive.replace(tzinfo=dt_util.get_default_time_zone())


@dataclass(frozen=True, kw_only=True)
class MillSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    requires: str = "control"


SENSORS: tuple[MillSensorDescription, ...] = (
    MillSensorDescription(
        key="ambient_temperature",
        translation_key="ambient_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: d["control"].get("ambient_temperature"),
    ),
    MillSensorDescription(
        key="raw_ambient_temperature",
        translation_key="raw_ambient_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["control"].get("raw_ambient_temperature"),
    ),
    MillSensorDescription(
        key="current_power",
        translation_key="current_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=lambda d: d["control"].get("current_power"),
    ),
    MillSensorDescription(
        key="control_signal",
        translation_key="control_signal",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: d["control"].get("control_signal"),
    ),
    MillSensorDescription(
        key="operation_mode",
        translation_key="operation_mode",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["control"].get("operation_mode"),
    ),
    MillSensorDescription(
        key="vacation_start",
        translation_key="vacation_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        requires="vacation_mode",
        value_fn=lambda d: _from_local_minutes(d["vacation_mode"].get("start_timestamp")),
    ),
    MillSensorDescription(
        key="vacation_end",
        translation_key="vacation_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        requires="vacation_mode",
        value_fn=lambda d: _from_local_minutes(d["vacation_mode"].get("end_timestamp")),
    ),
    MillSensorDescription(
        key="weekly_program",
        translation_key="weekly_program",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires="weekly_program",
        value_fn=lambda d: len(d["weekly_program"].get("timers") or []),
    ),
    MillSensorDescription(
        key="firmware",
        translation_key="firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires="status",
        value_fn=lambda d: d["status"].get("version"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        MillSensor(coordinator, desc)
        for desc in SENSORS
        if desc.requires == "control" or coordinator.supports(desc.requires)
    )


class MillSensor(MillEntity, SensorEntity):
    entity_description: MillSensorDescription

    def __init__(self, coordinator, description: MillSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        try:
            return self.entity_description.value_fn(self.coordinator.data)
        except (KeyError, TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "weekly_program":
            return {"timers": self.setting("weekly_program").get("timers")}
        return None
