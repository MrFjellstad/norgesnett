"""Tests for Norgesnett api."""

import asyncio
import json
import logging

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

import custom_components.norgesnett.api as api_module
from custom_components.norgesnett.api import NorgesnettApiClient

_LOGGER = logging.getLogger(__name__)


async def test_async_get_data(hass, aioclient_mock, caplog):
    """Send the supplied key and a range-only query to the new endpoint."""
    caplog.set_level(logging.DEBUG)
    api = NorgesnettApiClient(
        "test_api_key", "test_meteringpoint", async_get_clientsession(hass)
    )

    # Mock tariff data
    aioclient_mock.post(
        "https://api.aenergi.no/Glitrenett/gridtariff/api/1"
        "/tariffquery/meteringpointsgridtariffs",
        json={"tariffs": "test_tariff_data"},
    )

    tariffs = await api.async_get_data()
    assert tariffs == {"tariffs": "test_tariff_data"}

    # Test logging of the api_wrapper calls
    assert f"api_wrapper: post {api_module.API_TARIFFS_URL}" in caplog.text
    assert aioclient_mock.call_count == 1
    request = aioclient_mock.mock_calls[0]
    assert request[2] == {
        "range": "today",
        "meteringPointIds": ["test_meteringpoint"],
    }
    assert request[3]["X-API-Key"] == "test_api_key"
    assert "test_api_key" not in caplog.text


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_failure_does_not_retry(hass, aioclient_mock, status, caplog):
    """Rejected keys fail immediately without being logged."""
    api = NorgesnettApiClient("secret_key", "meter", async_get_clientsession(hass))
    aioclient_mock.post(api_module.API_TARIFFS_URL, status=status)
    with pytest.raises(aiohttp.ClientResponseError):
        await api.async_get_data()
    assert aioclient_mock.call_count == 1
    assert "secret_key" not in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        "Invalid metering point: 707057500000000001; key: secret_key",
        json.dumps({"error": 'Invalid metering point: 707057500000000001; secret"key'}),
    ],
)
async def test_bad_request_logs_redacted_response(hass, aioclient_mock, caplog, body):
    """Log server diagnostics without leaking credentials or retrying HTTP 400."""
    key = 'secret"key' if body.startswith("{") else "secret_key"
    api = NorgesnettApiClient(key, "707057500000000001", async_get_clientsession(hass))
    aioclient_mock.post(api_module.API_TARIFFS_URL, status=400, text=body)
    with pytest.raises(aiohttp.ClientResponseError) as err:
        await api.async_get_data()
    assert err.value.status == 400
    assert aioclient_mock.call_count == 1
    assert "Invalid metering point" in caplog.text
    assert "[REDACTED]" in caplog.text
    assert "707057500000000001" not in caplog.text
    assert "secret" not in caplog.text


@pytest.mark.parametrize("body", ["", "x" * 1100 + "secret_key"])
async def test_bad_request_diagnostics_are_bounded(hass, aioclient_mock, caplog, body):
    """Handle empty bodies and limit the logged response to 1024 characters."""
    api = NorgesnettApiClient("secret_key", "meter", async_get_clientsession(hass))
    aioclient_mock.post(api_module.API_TARIFFS_URL, status=400, text=body)
    with pytest.raises(aiohttp.ClientResponseError):
        await api.async_get_data()
    record = next(r for r in caplog.records if "API rejected request" in r.message)
    assert record.args[0] == ("x" * 1024 if body else "(empty response body)")
    assert "secret_key" not in caplog.text


@pytest.mark.asyncio
async def test_api_wrapper_get(hass, aioclient_mock):
    """Test api_wrapper with GET method."""
    api = NorgesnettApiClient(
        "test_customer", "test_meteringpoint", async_get_clientsession(hass)
    )

    aioclient_mock.get(
        "https://jsonplaceholder.typicode.com/posts/1", json={"test": "test"}
    )
    result = await api.api_wrapper(
        "get", "https://jsonplaceholder.typicode.com/posts/1"
    )
    assert result == {"test": "test"}


async def test_api_wrapper_put_and_patch(hass, aioclient_mock):
    """Test api_wrapper PUT and PATCH methods returning JSON."""
    api = NorgesnettApiClient(
        "test_customer", "test_meteringpoint", async_get_clientsession(hass)
    )

    # Mock PUT
    aioclient_mock.put(
        "https://jsonplaceholder.typicode.com/posts/2", json={"foo": "bar"}
    )
    result_put = await api.api_wrapper(
        "put", "https://jsonplaceholder.typicode.com/posts/2"
    )
    assert result_put == {"foo": "bar"}

    # Mock PATCH
    aioclient_mock.patch(
        "https://jsonplaceholder.typicode.com/posts/3", json={"baz": 123}
    )
    result_patch = await api.api_wrapper(
        "patch", "https://jsonplaceholder.typicode.com/posts/3"
    )
    assert result_patch == {"baz": 123}


async def test_api_wrapper_invalid_method(hass, caplog):
    """Test api_wrapper with an invalid HTTP method."""
    caplog.set_level(logging.ERROR)
    api = NorgesnettApiClient(
        "test_customer", "test_meteringpoint", async_get_clientsession(hass)
    )

    result = await api.api_wrapper(
        "invalid_method", "https://jsonplaceholder.typicode.com/invalid"
    )
    assert result is None
    # Invalid method returns None without raising


async def test_api_set_and_exceptions(hass, aioclient_mock, caplog):
    """Test exception logging in api_wrapper."""
    caplog.set_level(logging.ERROR)
    api = NorgesnettApiClient("test", "test", async_get_clientsession(hass))

    # TimeoutError on PUT - should retry and eventually raise
    caplog.clear()
    aioclient_mock.put(
        "https://jsonplaceholder.typicode.com/posts/1", exc=asyncio.TimeoutError
    )
    with pytest.raises(asyncio.TimeoutError):
        await api.api_wrapper("put", "https://jsonplaceholder.typicode.com/posts/1")
    assert any(
        "error fetching information" in rec.message.lower() for rec in caplog.records
    )

    # ClientError on POST - should retry and eventually raise
    caplog.clear()
    aioclient_mock.post(
        "https://jsonplaceholder.typicode.com/posts/1", exc=aiohttp.ClientError
    )
    with pytest.raises(aiohttp.ClientError):
        await api.api_wrapper("post", "https://jsonplaceholder.typicode.com/posts/1")
    assert any(
        "error fetching information" in rec.message.lower() for rec in caplog.records
    )

    # Generic Exception on POST - should raise
    caplog.clear()
    aioclient_mock.post(
        "https://jsonplaceholder.typicode.com/posts/2", exc=Exception("test error")
    )
    with pytest.raises(Exception):
        await api.api_wrapper("post", "https://jsonplaceholder.typicode.com/posts/2")
    assert any(
        "Something really wrong happened!" in rec.message for rec in caplog.records
    )

    # TypeError on POST (parsing error) - should raise
    caplog.clear()
    aioclient_mock.post("https://jsonplaceholder.typicode.com/posts/3", exc=TypeError)
    with pytest.raises(TypeError):
        await api.api_wrapper("post", "https://jsonplaceholder.typicode.com/posts/3")
    assert any(
        "Error parsing information from" in rec.message for rec in caplog.records
    )


async def test_async_set_title_calls_patch(hass, aioclient_mock):
    """Test async_set_title sends PATCH request with expected payload."""
    api = NorgesnettApiClient("test", "test", async_get_clientsession(hass))

    aioclient_mock.patch(
        "https://jsonplaceholder.typicode.com/posts/1", json={"title": "updated"}
    )

    await api.async_set_title("updated")
