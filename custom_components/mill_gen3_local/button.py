"""Buttons for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MillConfigEntry
from .api import MillLocalApi
from .entity import MillEntity


@dataclass(frozen=True, kw_only=True)
class MillButtonDescription(ButtonEntityDescription):
    press_fn: Callable[[MillLocalApi], Awaitable[None]]


BUTTONS: tuple[MillButtonDescription, ...] = (
    MillButtonDescription(
        key="increase_temperature",
        translation_key="increase_temperature",
        press_fn=lambda api: api.increase_set_temperature(),
    ),
    MillButtonDescription(
        key="decrease_temperature",
        translation_key="decrease_temperature",
        press_fn=lambda api: api.decrease_set_temperature(),
    ),
    MillButtonDescription(
        key="reboot",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda api: api.reboot(),
    ),
)
# soft-reset / hard-reset are deliberately NOT buttons (wipes config).
# Use mill_gen3_local.send_command if you really need them.


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(MillButton(coordinator, d) for d in BUTTONS)


class MillButton(MillEntity, ButtonEntity):
    entity_description: MillButtonDescription

    def __init__(self, coordinator, description: MillButtonDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self._write(self.entity_description.press_fn, self.coordinator.api)
