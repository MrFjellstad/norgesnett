"""
Custom integration to integrate Norgesnett with Home Assistant.

For more details about this integration, please refer to
https://github.com/MrFjellstad/norgesnett
"""

import asyncio
import importlib
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

if importlib.util.find_spec("homeassistant.core_config"):
    from homeassistant.core_config import Config
else:
    from homeassistant.core import Config

import voluptuous as vol
from aiohttp import ClientResponseError
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NorgesnettApiClient
from .const import (
    CONF_API_KEY,
    CONF_METERINGPOINT_ID,
    DOMAIN,
    PLATFORMS,
    STARTUP_MESSAGE,
)

SCAN_INTERVAL = timedelta(days=1)

_LOGGER: logging.Logger = logging.getLogger(__package__)

CONFIG_SCHEMA = (
    cv.config_entry_only_config_schema(DOMAIN)
    if hasattr(cv, "config_entry_only_config_schema")
    else (
        cv.empty_config_schema(DOMAIN)
        if hasattr(cv, "empty_config_schema")
        else vol.Schema({vol.Optional(DOMAIN): vol.Any()}, extra=vol.ALLOW_EXTRA)
    )
)


async def async_setup(hass: HomeAssistant, config: Config):
    """Set up this integration using YAML is not supported."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Set up this integration using UI."""
    if hass.data.get(DOMAIN) is None:
        hass.data.setdefault(DOMAIN, {})
        _LOGGER.info(STARTUP_MESSAGE)

    api_key = entry.data.get(CONF_API_KEY)
    if not api_key:
        raise ConfigEntryAuthFailed("Legg inn API-nøkkelen fra Glitre Nett")
    meteringpoint_id = entry.data[CONF_METERINGPOINT_ID]

    session = async_get_clientsession(hass)
    client = NorgesnettApiClient(api_key, meteringpoint_id, session)

    coordinator = NorgesnettDataUpdateCoordinator(hass, client=client)
    coordinator.entry_id = entry.entry_id
    await coordinator.async_refresh()

    if not coordinator.last_update_success:
        raise ConfigEntryNotReady

    hass.data[DOMAIN][entry.entry_id] = coordinator

    platforms = [
        platform for platform in PLATFORMS if entry.options.get(platform, True)
    ]
    coordinator.platforms = platforms
    await hass.config_entries.async_forward_entry_setups(entry, platforms)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


class NorgesnettDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from the API."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: NorgesnettApiClient,
    ) -> None:
        """Initialize."""
        self.api = client
        self.platforms: list[str] = []

        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=SCAN_INTERVAL)

    async def _async_update_data(self):
        """Update data via library."""

        try:
            result = await self.api.async_get_data()
            if result is None:
                raise UpdateFailed("No data received from API")
            _LOGGER.debug("Norgesnett _async_update_data, incoming result = %s", result)

            collections = result.get("gridTariffCollections") or []
            if not collections:
                raise UpdateFailed("Ingen gridTariffCollections i respons")
            return result
        except ClientResponseError as exception:
            if exception.status in (401, 403):
                raise ConfigEntryAuthFailed("API-nøkkelen ble avvist") from exception
            raise UpdateFailed(str(exception)) from exception
        except Exception as exception:
            self.logger.error(exception)
            raise UpdateFailed() from exception


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Handle removal of an entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    unloaded = all(
        await asyncio.gather(
            *[
                hass.config_entries.async_forward_entry_unload(entry, platform)
                for platform in PLATFORMS
                if platform in coordinator.platforms
            ]
        )
    )
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
