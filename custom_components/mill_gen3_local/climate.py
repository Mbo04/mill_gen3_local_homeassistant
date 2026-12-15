"""Climate entity + entity services for Mill Gen 3 Local."""

from __future__ import annotations

import calendar
from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import MillConfigEntry
from .api import MillError
from .const import (
    MAX_TEMP,
    MIN_TEMP,
    MODE_INDEPENDENT,
    MODE_INDIVIDUAL,
    MODE_OFF,
    MODE_WEEKLY,
    TEMP_TYPES_SETTABLE,
    TEMP_TYPES_TIMER,
    TEMP_TYPES_WEEKLY,
)
from .entity import MillEntity

PRESET_TO_MODE = {
    "control_individually": MODE_INDIVIDUAL,
    "weekly_program": MODE_WEEKLY,
    "independent_device": MODE_INDEPENDENT,
}
MODE_TO_PRESET = {v: k for k, v in PRESET_TO_MODE.items()}
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def local_unix_minutes(value: datetime) -> int:
    """Mill timers use *local* wall-clock time expressed as unix minutes."""
    local = dt_util.as_local(value) if value.tzinfo else value
    return calendar.timegm(local.replace(tzinfo=None).timetuple()) // 60


def weekly_minutes(day: str, time_str: str) -> int:
    hours, minutes = (int(x) for x in time_str.split(":")[:2])
    return DAYS.index(day) * 1440 + hours * 60 + minutes


WEEKLY_TIMER = vol.Schema(
    {
        vol.Required("day"): vol.In(DAYS),
        vol.Required("time"): cv.string,
        vol.Required("type"): vol.In(TEMP_TYPES_WEEKLY),
    }
)
ONE_SHOT_TIMER = vol.Schema(
    {
        vol.Required("at"): cv.datetime,
        vol.Required("type"): vol.In(TEMP_TYPES_TIMER),
    }
)


async def async_setup_entry(
    hass: HomeAssistant, entry: MillConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MillClimate(entry.runtime_data)])

    platform = entity_platform.async_get_current_platform()
    reg = platform.async_register_entity_service

    reg(
        "set_weekly_program",
        {vol.Required("timers"): vol.All(cv.ensure_list, [WEEKLY_TIMER])},
        "async_set_weekly_program",
    )
    reg(
        "overwrite_weekly_program",
        {
            vol.Required("type"): vol.In(TEMP_TYPES_SETTABLE),
            vol.Required("duration"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        },
        "async_overwrite_weekly_program",
    )
    reg(
        "set_non_repeatable_timers",
        {vol.Required("timers"): vol.All(cv.ensure_list, [ONE_SHOT_TIMER])},
        "async_set_non_repeatable_timers",
    )
    reg(
        "set_vacation_mode",
        {vol.Required("start"): cv.datetime, vol.Required("end"): cv.datetime},
        "async_set_vacation_mode",
    )
    reg("clear_vacation_mode", {}, "async_clear_vacation_mode")
    reg(
        "set_independent_temperature_now",
        {vol.Required("temperature"): vol.Coerce(float)},
        "async_set_independent_now",
    )
    reg(
        "set_open_window_parameters",
        {
            vol.Optional("enabled"): cv.boolean,
            vol.Optional("drop_temperature_threshold"): vol.Coerce(float),
            vol.Optional("drop_time_range"): vol.Coerce(int),
            vol.Optional("increase_temperature_threshold"): vol.Coerce(float),
            vol.Optional("increase_time_range"): vol.Coerce(int),
            vol.Optional("max_time"): vol.Coerce(int),
        },
        "async_set_open_window",
    )
    reg(
        "set_commercial_lock_limits",
        {
            vol.Required("min_temperature"): vol.Coerce(float),
            vol.Required("max_temperature"): vol.Coerce(float),
            vol.Optional("enabled", default=True): cv.boolean,
        },
        "async_set_commercial_lock_limits",
    )
    reg(
        "set_max_heater_power",
        {
            vol.Required("power"): vol.All(vol.Coerce(int), vol.Range(min=0)),
            vol.Optional("calibrate", default=False): cv.boolean,
        },
        "async_set_max_heater_power",
    )
    reg(
        "set_pid_parameters",
        {
            vol.Required("kp"): vol.Coerce(float),
            vol.Required("ki"): vol.Coerce(float),
            vol.Required("kd"): vol.Coerce(float),
            vol.Required("kd_filter_N"): vol.Coerce(float),
            vol.Required("windup_limit_percentage"): vol.All(
                vol.Coerce(float), vol.Range(min=0, max=100)
            ),
        },
        "async_set_pid",
    )
    reg(
        "set_hysteresis_parameters",
        {vol.Required("upper"): vol.Coerce(float), vol.Required("lower"): vol.Coerce(float)},
        "async_set_hysteresis",
    )
    reg(
        "set_custom_name",
        {vol.Required("name"): vol.All(cv.string, vol.Length(max=32))},
        "async_set_custom_name",
    )
    reg(
        "send_command",
        {
            vol.Required("endpoint"): cv.string,
            vol.Optional("method", default="GET"): vol.In(["GET", "POST"]),
            vol.Optional("payload"): dict,
        },
        "async_send_command",
        supports_response=SupportsResponse.OPTIONAL,
    )


class MillClimate(MillEntity, ClimateEntity):
    """The heater as a thermostat."""

    _attr_name = None
    _attr_translation_key = "heater"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = list(PRESET_TO_MODE)
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 0.5
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "climate")

    @property
    def _mode(self) -> str | None:
        return self.control.get("operation_mode")

    @property
    def current_temperature(self) -> float | None:
        return self.control.get("ambient_temperature")

    @property
    def target_temperature(self) -> float | None:
        return self.control.get("set_temperature")

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.OFF if self._mode == MODE_OFF else HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        if self._mode == MODE_OFF:
            return HVACAction.OFF
        if (self.control.get("current_power") or 0) > 0 or (
            self.control.get("control_signal") or 0
        ) > 0:
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def preset_mode(self) -> str | None:
        return MODE_TO_PRESET.get(self._mode)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "operation_mode": self._mode,
            "control_signal": self.control.get("control_signal"),
            "set_temperatures": self.coordinator.data.get("set_temperatures"),
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        await self._write(self.coordinator.api.set_temperature, float(temp), "Normal")
        # "Normal" is only used in individual/independent modes.
        if self._mode in (MODE_OFF, MODE_WEEKLY):
            await self._write(self.coordinator.api.set_operation_mode, MODE_INDIVIDUAL)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        mode = MODE_OFF if hvac_mode == HVACMode.OFF else MODE_INDIVIDUAL
        await self._write(self.coordinator.api.set_operation_mode, mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._write(self.coordinator.api.set_operation_mode, PRESET_TO_MODE[preset_mode])

    # ------------------------------------------------------------- services

    async def async_set_weekly_program(self, timers: list[dict[str, Any]]) -> None:
        try:
            payload = sorted(
                (
                    {"name": t["type"], "timestamp": weekly_minutes(t["day"], t["time"])}
                    for t in timers
                ),
                key=lambda t: t["timestamp"],
            )
        except (ValueError, IndexError) as err:
            raise ServiceValidationError(f"Bad time (use HH:MM): {err}") from err
        await self._write(self.coordinator.api.set_weekly_program, payload)

    async def async_overwrite_weekly_program(self, type: str, duration: int) -> None:  # noqa: A002
        await self._write(self.coordinator.api.overwrite_weekly_program, type, duration)

    async def async_set_non_repeatable_timers(self, timers: list[dict[str, Any]]) -> None:
        payload = sorted(
            ({"name": t["type"], "timestamp": local_unix_minutes(t["at"])} for t in timers),
            key=lambda t: t["timestamp"],
        )
        await self._write(self.coordinator.api.set_non_repeatable_timers, payload)

    async def async_set_vacation_mode(self, start: datetime, end: datetime) -> None:
        s, e = local_unix_minutes(start), local_unix_minutes(end)
        if e <= s:
            raise ServiceValidationError("end must be after start")
        await self._write(self.coordinator.api.set_vacation_mode, s, e)

    async def async_clear_vacation_mode(self) -> None:
        await self._write(self.coordinator.api.set_vacation_mode, 0, 0)

    async def async_set_independent_now(self, temperature: float) -> None:
        await self._write(self.coordinator.api.set_temperature_independent_now, temperature)

    async def async_set_open_window(self, **params: Any) -> None:
        current = {
            k: v
            for k, v in self.setting("open_window").items()
            if k not in ("status", "active_now")
        }
        current.update(params)
        await self._write(self.coordinator.api.set_open_window, **current)

    async def async_set_commercial_lock_limits(
        self, min_temperature: float, max_temperature: float, enabled: bool
    ) -> None:
        if min_temperature >= max_temperature:
            raise ServiceValidationError("min_temperature must be below max_temperature")
        await self._write(
            self.coordinator.api.set_commercial_lock_customization,
            enabled,
            min_temperature,
            max_temperature,
        )

    async def async_set_max_heater_power(self, power: int, calibrate: bool) -> None:
        await self._write(self.coordinator.api.set_max_heater_power, power, calibrate)

    async def async_set_pid(self, **params: Any) -> None:
        await self._write(self.coordinator.api.set_pid_parameters, **params)

    async def async_set_hysteresis(self, upper: float, lower: float) -> None:
        await self._write(self.coordinator.api.set_hysteresis_parameters, upper, lower)

    async def async_set_custom_name(self, name: str) -> None:
        await self._write(self.coordinator.api.set_custom_name, name)

    async def async_send_command(
        self, endpoint: str, method: str, payload: dict | None = None
    ) -> ServiceResponse:
        try:
            result = await self.coordinator.api.request(method, endpoint, payload)
        except MillError as err:
            raise HomeAssistantError(f"Mill request failed: {err}") from err
        if method == "POST":
            self.coordinator.request_settings_refresh()
            await self.coordinator.async_request_refresh()
        return result
