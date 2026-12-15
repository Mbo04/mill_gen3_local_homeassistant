"""Mill Gen 3 Local – full local REST API integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MillLocalApi
from .const import CONF_API_KEY, PLATFORMS
from .coordinator import MillCoordinator

type MillConfigEntry = ConfigEntry[MillCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MillConfigEntry) -> bool:
    """Set up a heater from a config entry."""
    api = MillLocalApi(
        entry.data[CONF_HOST],
        async_get_clientsession(hass, verify_ssl=False),
        entry.data.get(CONF_API_KEY),
    )
    coordinator = MillCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MillConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
