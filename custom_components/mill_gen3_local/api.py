"""Async client for the Mill Gen 3 local REST API.

Covers every endpoint in Mill's "Generation_3_REST_API" documentation.
Has no Home Assistant imports, so it can be used on its own.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 10


class MillError(Exception):
    """Base error."""


class MillConnectionError(MillError):
    """Device could not be reached."""


class MillAuthError(MillError):
    """API key missing or wrong."""


class MillResponseError(MillError):
    """Device answered with an error status (often: endpoint not supported)."""


class MillLocalApi:
    """Thin wrapper around the heater's HTTP(S) server."""

    def __init__(
        self,
        host: str,
        session: aiohttp.ClientSession,
        api_key: str | None = None,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        host = host.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
        self.host = host
        self._session = session
        self._api_key = api_key or None
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        # With an API key set the device switches to HTTPS with a self-signed cert.
        scheme = "https" if self._api_key else "http"
        self.base_url = f"{scheme}://{host}"

    # ------------------------------------------------------------------ core

    async def request(
        self, method: str, endpoint: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a request and return the decoded JSON body."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = {"Authentication": self._api_key} if self._api_key else {}
        try:
            async with self._session.request(
                method,
                url,
                json=payload,
                headers=headers,
                timeout=self._timeout,
                ssl=False if self._api_key else True,
            ) as resp:
                if resp.status in (401, 403):
                    raise MillAuthError(f"Unauthorized ({resp.status}) on {endpoint}")
                text = await resp.text()
                if resp.status >= 400:
                    raise MillResponseError(f"{endpoint}: HTTP {resp.status} {text[:200]}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise MillConnectionError(f"{method} {url}: {err}") from err

        try:
            data = json.loads(text) if text else {}
        except ValueError as err:
            raise MillResponseError(f"{endpoint}: invalid JSON: {text[:200]}") from err

        status = data.get("status", "ok")
        if status != "ok":
            raise MillResponseError(f"{endpoint}: status={status}")
        return data

    async def get(self, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self.request("GET", endpoint, payload)

    async def post(self, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self.request("POST", endpoint, payload)

    # --------------------------------------------------------------- basic

    async def get_status(self) -> dict[str, Any]:
        return await self.get("status")

    async def get_control_status(self) -> dict[str, Any]:
        return await self.get("control-status")

    async def reboot(self) -> None:
        await self.post("reboot")

    async def soft_reset(self) -> None:
        await self.post("soft-reset")

    async def hard_reset(self) -> None:
        await self.post("hard-reset")

    async def set_operation_mode(self, mode: str) -> None:
        await self.post("operation-mode", {"mode": mode})

    async def get_set_temperature(self, temp_type: str = "Normal") -> float:
        return (await self.get("set-temperature", {"type": temp_type}))["value"]

    async def set_temperature(self, value: float, temp_type: str = "Normal") -> None:
        await self.post("set-temperature", {"type": temp_type, "value": value})

    async def increase_set_temperature(self) -> None:
        await self.post("increase-set-temperature")

    async def decrease_set_temperature(self) -> None:
        await self.post("decrease-set-temperature")

    async def set_temperature_independent_now(self, temperature: float) -> None:
        """0.0 = always heating, 99.0 = always off (Independent device mode)."""
        await self.post("set-temperature-in-independent-mode-now", {"temperature": temperature})

    async def set_bool(self, endpoint: str, value: bool) -> None:
        """child-lock, commercial-lock, cloud-communication."""
        await self.post(endpoint, {"value": value})

    async def set_commercial_lock_customization(
        self, enabled: bool, min_temp: float, max_temp: float
    ) -> None:
        await self.post(
            "commercial-lock-customization",
            {
                "enabled": enabled,
                "min_allowed_temp_in_commercial_lock": min_temp,
                "max_allowed_temp_in_commercial_lock": max_temp,
            },
        )

    async def set_open_window(self, **params: Any) -> None:
        """enabled, drop_temperature_threshold, drop_time_range,
        increase_temperature_threshold, increase_time_range, max_time."""
        await self.post("open-window", params)

    async def set_weekly_program(self, timers: list[dict[str, Any]]) -> None:
        """timers: [{"name": "Comfort", "timestamp": <minutes since Mon 00:00>}]"""
        await self.post("weekly-program", {"timers": timers})

    async def set_non_repeatable_timers(self, timers: list[dict[str, Any]]) -> None:
        """timers: [{"name": "Normal"|"Off"|"AlwaysHeating", "timestamp": <local unix minutes>}]"""
        await self.post("non-repeatable-timers", {"non_repeatable_timers": timers})

    async def set_display_unit(self, unit: str) -> None:
        await self.post("display-unit", {"value": unit})

    async def set_predictive_heating_type(self, value: str) -> None:
        await self.post("predictive-heating-type", {"predictive_heating_type": value})

    async def overwrite_weekly_program(self, temp_type: str, duration: int) -> None:
        await self.post("overwrite-weekly-program", {"type": temp_type, "duration": duration})

    async def set_vacation_mode(self, start: int, end: int) -> None:
        """Local unix minutes. 0/0 disables."""
        await self.post("vacation-mode", {"start_timestamp": start, "end_timestamp": end})

    async def set_timezone_offset(self, minutes: int) -> None:
        await self.post("timezone-offset", {"timezone_offset": minutes})

    async def set_temperature_calibration_offset(self, value: float) -> None:
        await self.post("temperature-calibration-offset", {"value": value})

    async def set_oil_heater_power(self, percentage: int) -> None:
        await self.post("oil-heater-power", {"heating_level_percentage": percentage})

    async def set_additional_socket_mode(self, mode: int) -> None:
        await self.post("additional-socket-mode", {"additional_mode": mode})

    # -------------------------------------------------------------- advanced

    async def set_pid_parameters(self, **params: Any) -> None:
        """kp, ki, kd, kd_filter_N, windup_limit_percentage."""
        await self.post("pid-parameters", params)

    async def set_hysteresis_parameters(self, upper: float, lower: float) -> None:
        await self.post(
            "hysteresis-parameters",
            {"temp_hysteresis_upper": upper, "temp_hysteresis_lower": lower},
        )

    async def set_controller_type(self, regulator_type: str) -> None:
        await self.post("controller-type", {"regulator_type": regulator_type})

    async def set_limited_heating_power(self, percentage: int) -> None:
        await self.post("limited-heating-power", {"limited_heating_power": percentage})

    async def set_max_heater_power(self, power: int, calibrate: bool = False) -> None:
        await self.post("max-heater-power", {"power": power, "calibrate": calibrate})

    async def set_custom_name(self, name: str) -> None:
        await self.post("set-custom-name", {"device_name": name[:32]})

    async def get_config_parameter(self, name: str) -> Any:
        return (await self.get("config-parameter", {"name": name}))["value"]

    async def set_config_parameter(self, name: str, value: Any) -> None:
        await self.post("config-parameter", {"name": name, "value": value})

    async def ota_update(self, address: str) -> None:
        await self.post("ota-update", {"address": address})
