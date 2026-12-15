"""Switches for Mill Gen 3 Local."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MillConfigEntry
from .entity import MillEntity


@dataclass(frozen=True, kw_only=True)
class MillSwitchDescription(SwitchEntityDescription):
    data_key: str  # coordinator data key
    field: str = "value"


SWITCHES: tuple[MillSwitchDescription, ...] = (
    MillSwitchDescription(
        key="child_lock", translation_key="child_lock", data_key="child_lock",
        entity_category=EntityCategory.CONFIG,
    ),
    MillSwitchDescription(
        key="commercial_lock", translation_key="commercial_lock", data_key="commercial_lock",
        entity_category=EntityCategory.CONFIG,
    ),
    MillSwitchDescription(
        key="open_window_detection", translation_key="open_window_detection",
        data_key="open_window", field="enabled", entity_category=EntityCategory.CONFIG,
    ),
    MillSwitchDescription(
        key="commercial_lock_limits", translation_key="commercial_lock_limits",
        data_key="commercial_lock_customization", field="enabled",
        entity_category=EntityCategory.CONFIG,
    ),
    MillSwitchDescription(
        key="cloud_communication", translation_key="cloud_communication",
        data_key="cloud_communication", entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        MillSwitch(coordinator, d) for d in SWITCHES if coordinator.supports(d.data_key)
    )


class MillSwitch(MillEntity, SwitchEntity):
    entity_description: MillSwitchDescription

    def __init__(self, coordinator, description: MillSwitchDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        value = self.setting(self.entity_description.data_key).get(self.entity_description.field)
        return None if value is None else bool(value)

    async def _set(self, value: bool) -> None:
        api = self.coordinator.api
        key = self.entity_description.data_key
        if key == "open_window":
            params = {
                k: v for k, v in self.setting(key).items() if k not in ("status", "active_now")
            }
            params["enabled"] = value
            await self._write(api.set_open_window, **params)
        elif key == "commercial_lock_customization":
            s = self.setting(key)
            await self._write(
                api.set_commercial_lock_customization,
                value,
                s.get("min_allowed_temp_in_commercial_lock", 11),
                s.get("max_allowed_temp_in_commercial_lock", 30),
            )
        else:
            # child-lock, commercial-lock, cloud-communication
            await self._write(api.set_bool, key.replace("_", "-"), value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
