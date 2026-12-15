"""Select entities for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MillConfigEntry
from .api import MillLocalApi
from .const import CONTROLLER_TYPES, DISPLAY_UNITS, OPERATION_MODES, PREDICTIVE_TYPES
from .entity import MillEntity


def _slug(value: str) -> str:
    return value.lower().replace(" ", "_")


@dataclass(frozen=True, kw_only=True)
class MillSelectDescription(SelectEntityDescription):
    requires: str
    raw_options: list[str]
    value_fn: Callable[[dict[str, Any]], str | None]
    set_fn: Callable[[MillLocalApi, str], Awaitable[None]]


SELECTS: tuple[MillSelectDescription, ...] = (
    MillSelectDescription(
        key="operation_mode",
        translation_key="operation_mode",
        requires="control",
        raw_options=OPERATION_MODES,
        value_fn=lambda d: d["control"].get("operation_mode"),
        set_fn=lambda api, v: api.set_operation_mode(v),
    ),
    MillSelectDescription(
        key="predictive_heating_type",
        translation_key="predictive_heating_type",
        requires="predictive_heating_type",
        raw_options=PREDICTIVE_TYPES,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda d: d["predictive_heating_type"].get("predictive_heating_type"),
        set_fn=lambda api, v: api.set_predictive_heating_type(v),
    ),
    MillSelectDescription(
        key="display_unit",
        translation_key="display_unit",
        requires="display_unit",
        raw_options=DISPLAY_UNITS,
        entity_category=EntityCategory.CONFIG,
        # docs spell it "Farenheit" in one example
        value_fn=lambda d: {"Farenheit": "Fahrenheit"}.get(
            d["display_unit"].get("value"), d["display_unit"].get("value")
        ),
        set_fn=lambda api, v: api.set_display_unit(v),
    ),
    MillSelectDescription(
        key="controller_type",
        translation_key="controller_type",
        requires="controller_type",
        raw_options=CONTROLLER_TYPES,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["controller_type"].get("regulator_type"),
        set_fn=lambda api, v: api.set_controller_type(v),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        MillSelect(coordinator, d)
        for d in SELECTS
        if d.requires == "control" or coordinator.supports(d.requires)
    )


class MillSelect(MillEntity, SelectEntity):
    entity_description: MillSelectDescription

    def __init__(self, coordinator, description: MillSelectDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._map = {_slug(o): o for o in description.raw_options}
        self._attr_options = list(self._map)

    @property
    def current_option(self) -> str | None:
        try:
            raw = self.entity_description.value_fn(self.coordinator.data)
        except (KeyError, TypeError):
            return None
        slug = _slug(raw) if raw else None
        return slug if slug in self._map else None

    async def async_select_option(self, option: str) -> None:
        await self._write(
            self.entity_description.set_fn, self.coordinator.api, self._map[option]
        )
