"""Tests for config_flow of Norgesnett integration."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

import custom_components.norgesnett.config_flow as config_flow
from custom_components.norgesnett.const import (
    CONF_API_KEY,
    CONF_METERINGPOINT_ID,
    DOMAIN,
)


class DummyFlow(config_flow.NorgesnettFlowHandler):
    """Subclass to override credentials test and entry creation."""

    def __init__(self):
        super().__init__()
        self._errors = {}
        self.created = False

    async def _test_credentials(self, api_key, meteringpoint_id):
        # Return based on test input
        if api_key == "valid" and meteringpoint_id == "valid":
            return True
        return False

    def async_create_entry(self, title, data):
        self.created = True
        return {"type": FlowResultType.CREATE_ENTRY, "title": title, "data": data}


@pytest.fixture
def flow_handler(hass: HomeAssistant):
    """Return a fresh FlowHandler."""
    flow = DummyFlow()
    flow.hass = hass
    return flow


async def test_show_form_initial(flow_handler):
    """Test that initial form is shown."""
    result = await flow_handler.async_step_user()
    assert result["type"] == FlowResultType.FORM
    # Form schema keys
    schema = result["data_schema"]
    assert CONF_API_KEY in schema.schema
    assert CONF_METERINGPOINT_ID in schema.schema


@pytest.mark.parametrize(
    "cust, meter, expect_errors",
    [
        ("invalid", "invalid", True),
        ("valid", "valid", False),
    ],
)
async def test_user_step_credentials(flow_handler, cust, meter, expect_errors):
    """Test credentials handling in user step."""
    # Step with user_input
    result = await flow_handler.async_step_user(
        {CONF_API_KEY: cust, CONF_METERINGPOINT_ID: meter}
    )
    if expect_errors:
        assert result["type"] == FlowResultType.FORM
        assert flow_handler._errors.get("base") == "auth"
    else:
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert flow_handler.created
        assert result["title"] == meter
        assert result["data"] == {CONF_API_KEY: cust, CONF_METERINGPOINT_ID: meter}


async def test_create_entry_exception(flow_handler, caplog):
    """Simulate exception in create_entry branch."""

    # Monkeypatch create_entry to raise
    def raise_exc(*args, **kwargs):
        raise Exception("creation failed")

    flow_handler.async_create_entry = raise_exc

    result = await flow_handler.async_step_user(
        {CONF_API_KEY: "valid", CONF_METERINGPOINT_ID: "valid"}
    )
    assert result["type"] == FlowResultType.FORM
    assert flow_handler._errors.get("base") == "unknown"
    assert "Feil i async_create_entry" in caplog.text


async def test_unexpected_exception(flow_handler, caplog, monkeypatch):
    """Simulate unexpected exception in step."""

    # Monkeypatch _test_credentials to raise
    async def bad_test(*args, **kwargs):
        raise RuntimeError("test error")

    monkeypatch.setattr(flow_handler, "_test_credentials", bad_test)

    result = await flow_handler.async_step_user(
        {CONF_API_KEY: "test", CONF_METERINGPOINT_ID: "test"}
    )
    assert result["type"] == FlowResultType.FORM
    assert flow_handler._errors.get("base") == "unknown"
    assert "Uventet feil i config flow" in caplog.text


async def test_options_flow(hass: HomeAssistant):
    """Test options flow returns form and create entry."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    # Create dummy entry with empty options
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_API_KEY: "c", CONF_METERINGPOINT_ID: "m"},
        options={},
        entry_id="testid",
    )
    entry.add_to_hass(hass)
    options_handler = config_flow.NorgesnettOptionsFlowHandler(entry)
    options_handler.hass = hass
    options_handler.handler = entry.entry_id

    # Initial step
    result = await options_handler.async_step_init()
    assert result["type"] == FlowResultType.FORM

    # Submit options
    user_input = {p: False for p in config_flow.PLATFORMS}
    result2 = await options_handler.async_step_user(user_input)
    # Should create entry with updated options
    assert result2["type"] == FlowResultType.CREATE_ENTRY
    assert result2["data"] == user_input
    assert result2["title"] == entry.data[CONF_METERINGPOINT_ID]


def test_async_get_options_flow_returns_handler():
    """Test options-flow factory returns the expected handler class."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_API_KEY: "key", CONF_METERINGPOINT_ID: "meter"},
        options={},
        entry_id="factory",
    )
    handler = config_flow.NorgesnettFlowHandler.async_get_options_flow(entry)
    assert isinstance(handler, config_flow.NorgesnettOptionsFlowHandler)


@pytest.mark.asyncio
async def test_test_credentials_success_and_failure(hass: HomeAssistant):
    """Test credential probing helper success and failure paths."""
    flow = config_flow.NorgesnettFlowHandler()
    flow.hass = hass

    with patch(
        "custom_components.norgesnett.config_flow.NorgesnettApiClient.async_get_data",
        new=AsyncMock(return_value={"gridTariffCollections": [{}]}),
    ):
        assert await flow._test_credentials("key", "meter") is True

    with patch(
        "custom_components.norgesnett.config_flow.NorgesnettApiClient.async_get_data",
        new=AsyncMock(return_value={"gridTariffCollections": []}),
    ):
        assert await flow._test_credentials("key", "meter") is False


@pytest.mark.parametrize(
    "status, error",
    [(400, "invalid_request"), (401, "auth"), (403, "auth"), (500, "cannot_connect")],
)
async def test_api_error_shows_form(hass, aioclient_mock, status, error):
    """Distinguish rejected keys from connection failures."""
    from custom_components.norgesnett.const import API_TARIFFS_URL

    aioclient_mock.post(API_TARIFFS_URL, status=status)
    flow = config_flow.NorgesnettFlowHandler()
    flow.hass = hass
    result = await flow.async_step_user(
        {CONF_API_KEY: "key", CONF_METERINGPOINT_ID: "meter"}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_reauth_updates_existing_entry(hass, bypass_get_data):
    """An old installation gains a key without replacing its entry or options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="meter",
        data={"customer_id": "old_customer", CONF_METERINGPOINT_ID: "meter"},
        options={"sensor": False},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "reauth", "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["data_schema"]({CONF_API_KEY: "key"}) == {
        CONF_API_KEY: "key",
        CONF_METERINGPOINT_ID: "meter",
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_API_KEY: "key", CONF_METERINGPOINT_ID: "meter"},
    )
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "key"
    assert entry.data[CONF_METERINGPOINT_ID] == "meter"
    assert entry.options == {"sensor": False}
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
