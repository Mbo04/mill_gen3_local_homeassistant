"""Data update coordinator for Mill Gen 3 Local."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MillAuthError, MillConnectionError, MillError, MillLocalApi, MillResponseError
from .const import (
    DOMAIN,
    FAST_SCAN_INTERVAL,
    SETTING_ENDPOINTS,
    SLOW_REFRESH_EVERY,
    TEMP_TYPES_SETTABLE,
)

_LOGGER = logging.getLogger(__name__)


class MillCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls /control-status often and the settings endpoints rarely.

    data = {
        "control": {...},                 # /control-status
        "status": {...},                  # /status
        "<setting key>": {...},           # see SETTING_ENDPOINTS
        "set_temperatures": {"Normal": 21.0, ...},
    }
    Endpoints that answer with an error on first try are treated as
    unsupported by this device and are never polled again.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: MillLocalApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {api.host}",
            update_interval=timedelta(seconds=FAST_SCAN_INTERVAL),
        )
        self.api = api
        self.unsupported: set[str] = set()
        self._poll_count = 0
        self._force_slow = True

    def request_settings_refresh(self) -> None:
        """Make the next update also re-read the settings endpoints."""
        self._force_slow = True

    def supports(self, key: str) -> bool:
        return key not in self.unsupported and self.data is not None and key in self.data

    async def _async_update_data(self) -> dict[str, Any]:
        data: dict[str, Any] = dict(self.data or {})
        try:
            data["control"] = await self.api.get_control_status()
        except MillAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except MillError as err:
            raise UpdateFailed(str(err)) from err

        slow = self._force_slow or self._poll_count % SLOW_REFRESH_EVERY == 0
        self._poll_count += 1
        if slow:
            self._force_slow = False
            await self._refresh_settings(data)
        return data

    async def _refresh_settings(self, data: dict[str, Any]) -> None:
        first_run = "status" not in data
        for key, endpoint in SETTING_ENDPOINTS.items():
            if key in self.unsupported:
                continue
            try:
                data[key] = await self.api.get(endpoint)
            except MillResponseError as err:
                if first_run:
                    _LOGGER.debug("%s not supported by %s: %s", endpoint, self.api.host, err)
                    self.unsupported.add(key)
                else:
                    _LOGGER.debug("Failed to refresh %s: %s", endpoint, err)
            except MillConnectionError as err:
                _LOGGER.debug("Failed to refresh %s: %s", endpoint, err)

        temps: dict[str, float] = dict(data.get("set_temperatures", {}))
        for temp_type in TEMP_TYPES_SETTABLE:
            key = f"set_temperature_{temp_type}"
            if key in self.unsupported:
                continue
            try:
                temps[temp_type] = float(await self.api.get_set_temperature(temp_type))
            except (MillResponseError, KeyError, TypeError, ValueError) as err:
                if first_run:
                    _LOGGER.debug("set-temperature %s not readable: %s", temp_type, err)
                    self.unsupported.add(key)
            except MillConnectionError:
                pass
        data["set_temperatures"] = temps
        await self._sync_timezone(data)

    async def _sync_timezone(self, data: dict[str, Any]) -> None:
        """Keep the heater's UTC offset in step with HA (handles DST)."""
        if "timezone_offset" in self.unsupported or "timezone_offset" not in data:
            return
        offset = dt_util.now().utcoffset()
        wanted = int(offset.total_seconds() // 60) if offset else 0
        if data["timezone_offset"].get("timezone_offset") == wanted:
            return
        try:
            await self.api.set_timezone_offset(wanted)
        except MillError as err:
            _LOGGER.debug("Could not sync timezone offset: %s", err)
            return
        _LOGGER.info("Set timezone offset on %s to %s min", self.api.host, wanted)
        data["timezone_offset"] = {**data["timezone_offset"], "timezone_offset": wanted}
