"""Number entities for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MillConfigEntry
from .api import MillLocalApi
from .const import MAX_TEMP, MIN_TEMP, TEMP_TYPES_SETTABLE
from .coordinator import MillCoordinator
from .entity import MillEntity


@dataclass(frozen=True, kw_only=True)
class MillNumberDescription(NumberEntityDescription):
    requires: str
    value_fn: Callable[[dict[str, Any]], Any]
    set_fn: Callable[[MillLocalApi, dict[str, Any], float], Awaitable[None]]


def _temp_number(temp_type: str) -> MillNumberDescription:
    return MillNumberDescription(
        key=f"set_temperature_{temp_type.lower()}",
        translation_key=f"set_temperature_{temp_type.lower()}",
        requires=f"set_temperature_{temp_type}",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=MIN_TEMP,
        native_max_value=MAX_TEMP,
        native_step=0.5,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d, t=temp_type: d.get("set_temperatures", {}).get(t),
        set_fn=lambda api, d, v, t=temp_type: api.set_temperature(v, t),
    )


def _lock_limit(field: str, key: str) -> MillNumberDescription:
    def _set(api: MillLocalApi, d: dict[str, Any], v: float, field: str = field):
        s = dict(d.get("commercial_lock_customization") or {})
        s[field] = v
        return api.set_commercial_lock_customization(
            s.get("enabled", False),
            s.get("min_allowed_temp_in_commercial_lock", 11),
            s.get("max_allowed_temp_in_commercial_lock", 30),
        )

    return MillNumberDescription(
        key=key,
        translation_key=key,
        requires="commercial_lock_customization",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=MIN_TEMP,
        native_max_value=MAX_TEMP,
        native_step=0.5,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d, f=field: (d.get("commercial_lock_customization") or {}).get(f),
        set_fn=_set,
    )


NUMBERS: tuple[MillNumberDescription, ...] = (
    *(_temp_number(t) for t in TEMP_TYPES_SETTABLE),
    MillNumberDescription(
        key="limited_heating_power",
        translation_key="limited_heating_power",
        requires="limited_heating_power",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=10,
        native_max_value=100,
        native_step=1,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d: d["limited_heating_power"].get("limited_heating_power"),
        set_fn=lambda api, d, v: api.set_limited_heating_power(int(v)),
    ),
    MillNumberDescription(
        key="temperature_calibration_offset",
        translation_key="temperature_calibration_offset",
        requires="temperature_calibration_offset",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=-10,
        native_max_value=10,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d: d["temperature_calibration_offset"].get("value"),
        set_fn=lambda api, d, v: api.set_temperature_calibration_offset(v),
    ),
    MillNumberDescription(
        key="timezone_offset",
        translation_key="timezone_offset",
        requires="timezone_offset",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        native_min_value=-840,
        native_max_value=720,
        native_step=15,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d: d["timezone_offset"].get("timezone_offset"),
        set_fn=lambda api, d, v: api.set_timezone_offset(int(v)),
    ),
    _lock_limit("min_allowed_temp_in_commercial_lock", "commercial_lock_min"),
    _lock_limit("max_allowed_temp_in_commercial_lock", "commercial_lock_max"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities = []
    for d in NUMBERS:
        if d.requires.startswith("set_temperature_"):
            temp_type = d.requires.removeprefix("set_temperature_")
            if d.requires in coordinator.unsupported or temp_type not in coordinator.data.get(
                "set_temperatures", {}
            ):
                continue
        elif not coordinator.supports(d.requires):
            continue
        entities.append(MillNumber(coordinator, d))
    async_add_entities(entities)


class MillNumber(MillEntity, NumberEntity):
    entity_description: MillNumberDescription

    def __init__(self, coordinator: MillCoordinator, description: MillNumberDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        try:
            return self.entity_description.value_fn(self.coordinator.data)
        except (KeyError, TypeError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        await self._write(
            self.entity_description.set_fn, self.coordinator.api, self.coordinator.data, value
        )
