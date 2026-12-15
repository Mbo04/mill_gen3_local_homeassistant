"""End-to-end test against a mocked heater (convection heater: no limited-heating-power)."""
import json
from datetime import datetime

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mill_gen3_local.const import DOMAIN

HOST = "192.168.1.50"
U = f"http://{HOST}"

GETS = {
    "status": {"name": "convection heater gen. 3", "custom_name": "Stue", "version": "0x230101",
               "operation_key": "", "mac_address": "AA:BB:CC:DD:EE:FF", "status": "ok"},
    "control-status": {"ambient_temperature": 20.5, "current_power": 600, "control_signal": 50,
                       "lock_active": False, "open_window_active_now": False,
                       "raw_ambient_temperature": 21.0, "set_temperature": 21.0, "switched_on": True,
                       "connected_to_cloud": False, "operation_mode": "Control individually", "status": "ok"},
    "operation-mode": {"mode": "Control individually", "status": "ok"},
    "child-lock": {"value": False, "status": "ok"},
    "commercial-lock": {"value": False, "status": "ok"},
    "commercial-lock-customization": {"enabled": False, "min_allowed_temp_in_commercial_lock": 11,
                                      "max_allowed_temp_in_commercial_lock": 30, "status": "ok"},
    "open-window": {"active_now": False, "drop_temperature_threshold": 5, "drop_time_range": 900,
                    "enabled": True, "increase_temperature_threshold": 3, "increase_time_range": 900,
                    "max_time": 3600, "status": "ok"},
    "display-unit": {"value": "Celsius", "status": "ok"},
    "predictive-heating-type": {"predictive_heating_type": "Off", "status": "ok"},
    "temperature-calibration-offset": {"value": 0.0, "status": "ok"},
    "controller-type": {"regulator_type": "hysteresis_or_slow_pid", "status": "ok"},
    "cloud-communication": {"value": False, "status": "ok"},
    "timezone-offset": {"timezone_offset": 60, "status": "ok"},
    "vacation-mode": {"start_timestamp": 0, "end_timestamp": 0, "status": "ok"},
    "weekly-program": {"timers": [{"name": "Comfort", "timestamp": 390}], "active": False, "status": "ok"},
    "non-repeatable-timers": {"non_repeatable_timers": [], "active": False, "status": "ok"},
    "set-temperature": {"value": 21.0, "status": "ok"},
}
POSTS = ["operation-mode", "set-temperature", "child-lock", "open-window", "weekly-program",
         "vacation-mode", "non-repeatable-timers", "reboot", "predictive-heating-type",
         "commercial-lock-customization", "set-custom-name", "display-unit"]


def mock_device(aioclient_mock):
    for ep, body in GETS.items():
        aioclient_mock.get(f"{U}/{ep}", json=body)
    # unsupported on convection heaters
    aioclient_mock.get(f"{U}/limited-heating-power", status=400, text='{"status":"Bad request"}')
    aioclient_mock.post(f"{U}/timezone-offset", json={"status": "ok"})
    for ep in POSTS:
        aioclient_mock.post(f"{U}/{ep}", json={"status": "ok"})


def posts(aioclient_mock, ep):
    return [c[2] for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/" + ep)]


async def test_config_flow(hass: HomeAssistant, aioclient_mock):
    mock_device(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST, "api_key": ""})
    assert result["type"] == "create_entry"
    assert result["title"] == "Stue"
    assert result["result"].unique_id == "aa:bb:cc:dd:ee:ff"


async def test_cannot_connect(hass: HomeAssistant, aioclient_mock):
    import asyncio
    aioclient_mock.get(f"{U}/status", exc=asyncio.TimeoutError)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST, "api_key": ""})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_full(hass: HomeAssistant, aioclient_mock):
    mock_device(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="aa:bb:cc:dd:ee:ff",
                            data={CONF_HOST: HOST, "api_key": None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # HA test tz is US/Pacific -> heater offset 60 must be corrected
    tz = posts(aioclient_mock, "timezone-offset")
    assert tz and tz[-1]["timezone_offset"] in (-480, -420), tz
    ents = sorted(e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id))
    print("\n".join(ents))
    assert not any("limited_heating_power" in e for e in ents)

    st = hass.states.get("climate.stue")
    assert st.state == "heat" and st.attributes["current_temperature"] == 20.5
    assert st.attributes["hvac_action"] == "heating"
    assert st.attributes["preset_mode"] == "control_individually"
    assert hass.states.get("sensor.stue_power").state == "600"
    assert hass.states.get("switch.stue_open_window_detection").state == "on"
    assert hass.states.get("select.stue_operation_mode").state == "control_individually"

    await hass.services.async_call("climate", "set_temperature",
                                   {"entity_id": "climate.stue", "temperature": 22.5}, blocking=True)
    assert posts(aioclient_mock, "set-temperature")[-1] == {"type": "Normal", "value": 22.5}

    await hass.services.async_call("climate", "set_hvac_mode",
                                   {"entity_id": "climate.stue", "hvac_mode": "off"}, blocking=True)
    assert posts(aioclient_mock, "operation-mode")[-1] == {"mode": "Off"}

    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.stue_child_lock"}, blocking=True)
    assert posts(aioclient_mock, "child-lock")[-1] == {"value": True}

    await hass.services.async_call("switch", "turn_off",
                                   {"entity_id": "switch.stue_open_window_detection"}, blocking=True)
    ow = posts(aioclient_mock, "open-window")[-1]
    assert ow["enabled"] is False and ow["max_time"] == 3600 and "active_now" not in ow

    await hass.services.async_call("select", "select_option",
                                   {"entity_id": "select.stue_predictive_heating", "option": "advanced"}, blocking=True)
    assert posts(aioclient_mock, "predictive-heating-type")[-1] == {"predictive_heating_type": "Advanced"}

    await hass.services.async_call("number", "set_value",
                                   {"entity_id": "number.stue_commercial_lock_max", "value": 24}, blocking=True)
    assert posts(aioclient_mock, "commercial-lock-customization")[-1]["max_allowed_temp_in_commercial_lock"] == 24

    await hass.services.async_call(DOMAIN, "set_weekly_program", {"entity_id": "climate.stue", "timers": [
        {"day": "tue", "time": "22:00", "type": "Sleep"}, {"day": "mon", "time": "06:30", "type": "Comfort"}]},
        blocking=True)
    assert posts(aioclient_mock, "weekly-program")[-1] == {"timers": [
        {"name": "Comfort", "timestamp": 390}, {"name": "Sleep", "timestamp": 1440 + 1320}]}

    await hass.config.async_update(time_zone="Europe/Oslo")
    await hass.services.async_call(DOMAIN, "set_vacation_mode", {"entity_id": "climate.stue",
        "start": "2021-05-17 10:41:00", "end": "2021-05-20 10:41:00"}, blocking=True)
    vm = posts(aioclient_mock, "vacation-mode")[-1]
    assert vm["start_timestamp"] == 27020801, vm

    resp = await hass.services.async_call(DOMAIN, "send_command",
        {"entity_id": "climate.stue", "endpoint": "status", "method": "GET"}, blocking=True, return_response=True)
    assert resp["climate.stue"]["mac_address"] == "AA:BB:CC:DD:EE:FF"

    await hass.services.async_call("button", "press", {"entity_id": "button.stue_restart"}, blocking=True)
    assert posts(aioclient_mock, "reboot")

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_api_key_uses_https(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"https://{HOST}/status", json=GETS["status"])
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST, "api_key": "secret"})
    assert result["type"] == "create_entry"
    call = aioclient_mock.mock_calls[-1]
    assert call[3]["Authentication"] == "secret"
