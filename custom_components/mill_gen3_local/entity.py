"""Base entity for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import MillError
from .const import DOMAIN, MANUFACTURER
from .coordinator import MillCoordinator


class MillEntity(CoordinatorEntity[MillCoordinator]):
    """Common device info and write helper."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MillCoordinator, key: str) -> None:
        super().__init__(coordinator)
        status = coordinator.data.get("status", {})
        uid = coordinator.config_entry.unique_id or coordinator.api.host
        self._attr_unique_id = f"{uid}_{key}"
        mac = status.get("mac_address")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            connections={(CONNECTION_NETWORK_MAC, mac.lower())} if mac else set(),
            manufacturer=MANUFACTURER,
            model=status.get("name", "Gen 3 heater"),
            name=status.get("custom_name") or status.get("name") or "Mill heater",
            sw_version=status.get("version"),
            configuration_url=coordinator.api.base_url,
        )

    @property
    def control(self) -> dict[str, Any]:
        return self.coordinator.data.get("control", {})

    def setting(self, key: str) -> dict[str, Any]:
        return self.coordinator.data.get(key) or {}

    async def _write(
        self, call: Callable[..., Awaitable[Any]], *args: Any, settings: bool = True, **kwargs: Any
    ) -> None:
        """Run an API write, then refresh."""
        try:
            await call(*args, **kwargs)
        except MillError as err:
            raise HomeAssistantError(f"Mill request failed: {err}") from err
        if settings:
            self.coordinator.request_settings_refresh()
        await self.coordinator.async_request_refresh()
