"""Binary sensors for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MillConfigEntry
from .entity import MillEntity


@dataclass(frozen=True, kw_only=True)
class MillBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


BINARY_SENSORS: tuple[MillBinaryDescription, ...] = (
    MillBinaryDescription(
        key="heating",
        translation_key="heating",
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=lambda c: c.get("switched_on"),
    ),
    MillBinaryDescription(
        key="open_window",
        translation_key="open_window",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda c: c.get("open_window_active_now"),
    ),
    MillBinaryDescription(
        key="lock_active",
        translation_key="lock_active",
        device_class=BinarySensorDeviceClass.LOCK,
        # HA lock class: on = unlocked, so invert
        value_fn=lambda c: None if c.get("lock_active") is None else not c["lock_active"],
    ),
    MillBinaryDescription(
        key="connected_to_cloud",
        translation_key="connected_to_cloud",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.get("connected_to_cloud"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(MillBinarySensor(coordinator, d) for d in BINARY_SENSORS)


class MillBinarySensor(MillEntity, BinarySensorEntity):
    entity_description: MillBinaryDescription

    def __init__(self, coordinator, description: MillBinaryDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        value = self.entity_description.value_fn(self.control)
        return None if value is None else bool(value)
