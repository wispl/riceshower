import asyncio
import ssl

import aiohttp
from aiolimiter import AsyncLimiter

# Ratelimited implementation of fetch so we don't get IP banned
# Also use a shared session to reduce network latency just a bit.

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
}

CONCURRENCY = 4               # number of coroutines running at any time
LIMITER = AsyncLimiter(1, 1)  # ratelimit to 1 requests/sec

# Lazily instantiate this because we need to be in coroutine to create one.
_SESSION_HOLDER: list[aiohttp.ClientSession] = []


def _create_session() -> aiohttp.ClientSession:
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    # JBIS doesn't work without this, this is not good but oh well...
    ssl_ctx.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(limit=CONCURRENCY, ssl=ssl_ctx)
    timeout = aiohttp.ClientTimeout(sock_connect=5, sock_read=15)
    return aiohttp.ClientSession(connector=connector, timeout=timeout, headers=HEADERS)


def get_session() -> aiohttp.ClientSession:
    if not _SESSION_HOLDER or _SESSION_HOLDER[0].closed:
        _SESSION_HOLDER.clear()
        _SESSION_HOLDER.append(_create_session())
    return _SESSION_HOLDER[0]


async def close_session() -> None:
    if _SESSION_HOLDER:
        await _SESSION_HOLDER.pop().close()


async def fetch(
    url: str,
    params: dict | None = None,
    retries: int = 4,
) -> str | None:
    session = get_session()
    for attempt in range(retries):
        async with LIMITER:
            try:
                async with session.get(url, params=params) as res:
                    if res.status == 404:
                        return None
                    if res.status_code == 403:
                        cooldown = 60.0 * (attempt + 1)
                        print(f"[403 WAF] Cooling down for {cooldown:.0f}s...")
                        await asyncio.sleep(cooldown)
                        continue
                    if res.status in (429, 500, 502, 503, 504):
                        await asyncio.sleep(2.0 * (2**attempt))
                        continue
                    res.raise_for_status()
                    return await res.text(encoding="utf-8", errors="replace")
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt == retries - 1:
                    raise
                await asyncio.sleep(2.0 * (2**attempt))
    return None
