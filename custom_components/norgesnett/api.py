"""Sample API Client."""

import asyncio
import json
import logging
import socket
from typing import Optional

import aiohttp
import async_timeout

from .const import API_TARIFFS_URL

TIMEOUT = 20

_LOGGER: logging.Logger = logging.getLogger(__package__)

HEADERS = {"Content-type": "application/json; charset=UTF-8"}


class NorgesnettApiClient:
    def __init__(
        self, api_key: str, meteringpoint_id: str, session: aiohttp.ClientSession
    ) -> None:
        """Sample API Client."""
        self._api_key = api_key
        self._meteringpoint_id = meteringpoint_id
        self._session = session

    async def async_get_data(self) -> dict:
        """Get data from the API."""
        headers = {
            "X-API-Key": self._api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        # Get the tariff data
        request = {
            "range": "today",
            "meteringPointIds": [self._meteringpoint_id],
        }
        url = API_TARIFFS_URL
        tariffs = await self.api_wrapper("post", url, data=request, headers=headers)
        return tariffs

    async def async_set_title(self, value: str) -> None:
        """Get data from the API."""
        url = "https://jsonplaceholder.typicode.com/posts/1"
        await self.api_wrapper("patch", url, data={"title": value}, headers=HEADERS)

    async def api_wrapper(
        self,
        method: str,
        url: str,
        data: Optional[dict] = None,
        headers: Optional[dict] = None,
        max_attempts: int = 3,
        base_delay: float = 1.0,
    ) -> dict:
        """Get information from the API with retry and exponential backoff."""
        _LOGGER.info("api_wrapper: %s %s", method, url)
        data = {} if data is None else data
        headers = {} if headers is None else headers

        delay = base_delay
        for attempt in range(1, max_attempts + 1):
            try:
                async with async_timeout.timeout(TIMEOUT):
                    if method == "get":
                        response = await self._session.get(url, headers=headers)
                        response.raise_for_status()
                        return await response.json()

                    if method == "put":
                        response = await self._session.put(
                            url, headers=headers, json=data
                        )
                        response.raise_for_status()
                        return await response.json()

                    if method == "patch":
                        response = await self._session.patch(
                            url, headers=headers, json=data
                        )
                        response.raise_for_status()
                        return await response.json()

                    if method == "post":
                        response = await self._session.post(
                            url, headers=headers, json=data
                        )
                        if response.status == 400:
                            details = await response.text(errors="replace")
                            sensitive_values = {
                                value
                                for value in (self._api_key, self._meteringpoint_id)
                                if value
                            }
                            sensitive_values.update(
                                json.dumps(value)[1:-1]
                                for value in tuple(sensitive_values)
                            )
                            for value in sorted(
                                sensitive_values, key=len, reverse=True
                            ):
                                details = details.replace(value, "[REDACTED]")
                            _LOGGER.error(
                                "API rejected request (HTTP 400). Response: %r",
                                details[:1024] or "(empty response body)",
                            )
                        response.raise_for_status()
                        return await response.json()

            except (
                asyncio.TimeoutError,
                aiohttp.ClientError,
                socket.gaierror,
            ) as exception:
                if (
                    isinstance(exception, aiohttp.ClientResponseError)
                    and exception.status == 400
                ):
                    raise
                if isinstance(
                    exception, aiohttp.ClientResponseError
                ) and exception.status in (401, 403):
                    _LOGGER.error(
                        "API authentication failed (HTTP %s)", exception.status
                    )
                    raise
                _LOGGER.error(
                    "Attempt %s/%s error fetching information from %s - %s",
                    attempt,
                    max_attempts,
                    url,
                    exception,
                )
                if attempt == max_attempts:
                    _LOGGER.error(
                        "All attempts to fetch information from %s failed", url
                    )
                    raise
                await asyncio.sleep(delay)
                delay *= 2
            except (KeyError, TypeError) as exception:
                _LOGGER.error(
                    "Error parsing information from %s - %s",
                    url,
                    exception,
                )
                raise
            except Exception as exception:  # pylint: disable=broad-except
                _LOGGER.error("Something really wrong happened! - %s", exception)
                raise
        return None
