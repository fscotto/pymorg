import asyncio
import logging
import time
from typing import Any

import aiohttp
from shazamio import Shazam
from shazamio.interfaces.client import HTTPClientInterface

logger = logging.getLogger(__name__)


class ShazamError(Exception):
    pass


class ThrottledHTTPClient(HTTPClientInterface):
    """HTTP client that paces the requests and waits out Shazam rate limits."""

    MIN_INTERVAL = 3.0  # seconds between two requests
    FIRST_BACKOFF = 10.0
    MAX_BACKOFF = 600.0
    MAX_ERRORS = 5  # server or network errors; rate limits are retried forever
    TIMEOUT = 60.0

    def __init__(self):
        self.__next_request: float = 0.0
        self.__turn = asyncio.Lock()
        self.__session: aiohttp.ClientSession | None = None

    async def close(self):
        if self.__session:
            await self.__session.close()
            self.__session = None

    async def request(self, method: str, url: str, *args, **kwargs) -> Any:
        errors = 0
        backoff = self.FIRST_BACKOFF
        if self.__session is None:
            self.__session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.TIMEOUT))
        while True:
            await self.__pace()
            retry_after = None
            try:
                async with self.__session.request(method, url, **kwargs) as resp:
                    if resp.status == 200:
                        return await resp.json(content_type=None)
                    if resp.status != 429 and resp.status < 500:
                        raise ShazamError(f"Shazam answered HTTP {resp.status}")
                    reason = f"HTTP {resp.status}"
                    rate_limited = resp.status == 429
                    retry_after = resp.headers.get("Retry-After")
            except ValueError as e:
                raise ShazamError("Shazam answered with invalid JSON") from e
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                reason = repr(e)
                rate_limited = False

            if not rate_limited:
                errors += 1
                if errors >= self.MAX_ERRORS:
                    raise ShazamError(f"Giving up after {errors} errors, last one: {reason}")

            delay = backoff
            if retry_after and retry_after.isdigit():
                delay = max(float(retry_after), self.MIN_INTERVAL)
            backoff = min(backoff * 2, self.MAX_BACKOFF)
            logger.warning(f"{reason}: retrying in {delay:.0f}s")
            await asyncio.sleep(delay)

    async def __pace(self):
        async with self.__turn:
            # Loop because a rate limit can move the deadline while we sleep
            while (wait := self.__next_request - time.monotonic()) > 0:
                await asyncio.sleep(wait)
            self.__next_request = time.monotonic() + self.MIN_INTERVAL


class ShazamClient:
    def __init__(self):
        self.__http = ThrottledHTTPClient()
        self.__client: Shazam = Shazam(http_client=self.__http)
        self.__albums: dict[int, asyncio.Task] = {}

    async def recognize(self, data: str) -> dict[str, Any]:
        return await self.__client.recognize(data)

    async def album(self, album_id: int) -> dict[str, Any]:
        # Songs of the same album share one lookup, even while it is still running
        task = self.__albums.get(album_id)
        if task is None or (task.done() and (task.cancelled() or task.exception())):
            task = asyncio.create_task(self.__client.search_album(album_id=album_id))
            self.__albums[album_id] = task
        return await asyncio.shield(task)

    async def close(self):
        await self.__http.close()
