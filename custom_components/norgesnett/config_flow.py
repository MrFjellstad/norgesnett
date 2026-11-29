"""Adds config flow for Norgesnett."""

import asyncio
import logging

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import NorgesnettApiClient
from .const import CONF_API_KEY, CONF_METERINGPOINT_ID, DOMAIN, PLATFORMS

_LOGGER = logging.getLogger(__name__)


class NorgesnettFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for norgesnett."""

    VERSION = 1
    CONNECTION_CLASS = config_entries.CONN_CLASS_CLOUD_POLL

    # def __init__(self):
    #     """Initialize."""
    #     # super().__init__(hass, config)
    #     self._errors = {}

    async def async_step_user(self, user_input=None):
        """Handle a flow initialized by the user."""
        self._errors = {}
        try:
            # Uncomment the next 2 lines if only a single instance of the integration is allowed:
            # if self._async_current_entries():
            #     return self.async_abort(reason="single_instance_allowed")

            if user_input is not None:
                valid = await self._test_credentials(
                    user_input[CONF_API_KEY], user_input[CONF_METERINGPOINT_ID]
                )
                if valid:
                    if self.context.get("source") == config_entries.SOURCE_REAUTH:
                        return self.async_update_reload_and_abort(
                            self._get_reauth_entry(), data_updates=user_input
                        )
                    try:
                        return self.async_create_entry(
                            title=user_input[CONF_METERINGPOINT_ID], data=user_input
                        )
                    except Exception as err:
                        _LOGGER.exception("Feil i async_create_entry %s", err)
                        self._errors["base"] = "unknown"
                        return await self._show_config_form(user_input)
                else:
                    self._errors["base"] = "auth"

                return await self._show_config_form(user_input)

            user_input = {}
            # Provide defaults for form
            user_input[CONF_API_KEY] = ""
            user_input[CONF_METERINGPOINT_ID] = ""
            return await self._show_config_form(user_input)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            if isinstance(err, aiohttp.ClientResponseError) and err.status == 400:
                _LOGGER.error("Glitre Nett API avviste forespørselen (HTTP 400)")
                self._errors["base"] = "invalid_request"
            else:
                _LOGGER.exception("Kunne ikke koble til Glitre Nett API")
                self._errors["base"] = "cannot_connect"
            return await self._show_config_form(user_input)
        except Exception:
            _LOGGER.exception("Uventet feil i config flow")
            # Møter UI-feilmedingen: gir grunnleggende tilbakemelding
            self._errors["base"] = "unknown"
            return await self._show_config_form(user_input)

    async def async_step_reauth(self, entry_data):
        """Ask existing installations for their Glitre Nett API key."""
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return NorgesnettOptionsFlowHandler(config_entry)

    async def _show_config_form(self, user_input):  # pylint: disable=unused-argument
        """Show the configuration form to edit location data."""
        meteringpoint_field = vol.Required(CONF_METERINGPOINT_ID)
        if self.context.get("source") == config_entries.SOURCE_REAUTH:
            meteringpoint_field = vol.Required(
                CONF_METERINGPOINT_ID,
                default=self._get_reauth_entry().data[CONF_METERINGPOINT_ID],
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                    meteringpoint_field: str,
                }
            ),
            errors=self._errors,
        )

    async def _test_credentials(self, api_key, meteringpoint_id):
        """Return true if credentials is valid."""
        _LOGGER.debug("Tester credentials")
        try:
            session = async_get_clientsession(self.hass)
            client = NorgesnettApiClient(api_key, meteringpoint_id, session)
            result = await client.async_get_data()
        except aiohttp.ClientResponseError as err:
            if err.status in (401, 403):
                _LOGGER.error("API authentication failed (HTTP %s)", err.status)
                return False
            raise
        if not result.get("gridTariffCollections"):
            _LOGGER.error("Ingen tariffer returnert for målepunktet")
            return False
        return True


class NorgesnettOptionsFlowHandler(config_entries.OptionsFlow):
    """Config flow options handler for norgesnett."""

    def __init__(self, config_entry):
        """Initialize options flow."""
        self._config_entry = config_entry
        self.options = {}

    @property
    def config_entry(self):
        """Return config entry."""
        return self._config_entry

    async def async_step_init(self, user_input=None):  # pylint: disable=unused-argument
        """Manage the options."""
        self.options = dict(self.config_entry.options)
        return await self.async_step_user()

    async def async_step_user(self, user_input=None):
        """Handle a flow initialized by the user."""
        self._errors = {}
        if user_input is not None:
            self.options.update(user_input)
            return await self._update_options()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(x, default=self.options.get(x, True)): bool
                    for x in sorted(PLATFORMS)
                }
            ),
        )

    async def _update_options(self):
        """Update config entry options."""
        return self.async_create_entry(
            title=self.config_entry.data[CONF_METERINGPOINT_ID], data=self.options
        )
