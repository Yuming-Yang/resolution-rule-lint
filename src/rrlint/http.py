"""A polite, caching HTTP GET client for public CFTC pages.

Every response is cached on disk by URL, so re-running a command never repeats a
request. Requests that do reach the network are spaced at least ``min_interval``
seconds apart (DECISIONS.md, D7).
"""

from __future__ import annotations

import hashlib
import http.client
import os
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

USER_AGENT = "rrlint/0.1 (research; +https://github.com/Yuming-Yang/resolution-rule-lint)"
DEFAULT_CACHE = Path(os.environ.get("RRLINT_CACHE_DIR", "cache"))

Transport = Callable[[str], bytes]


class FetchError(OSError):
    """A request that had to reach the network failed there.

    Raised for the transport's ``OSError`` (URLError, timeout, refusal) and for
    ``http.client.HTTPException`` (a reply that is not HTTP, or one cut short).
    """

    def __init__(self, url: str, cause: Exception) -> None:
        super().__init__(str(cause) or type(cause).__name__)
        self.url = url


def _urlopen(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


class Fetcher:
    """GET with an on-disk cache and a minimum interval between network requests."""

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE,
        min_interval: float = 2.0,
        transport: Transport = _urlopen,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cache_dir = Path(cache_dir) / "http"
        self.min_interval = min_interval
        self.transport = transport
        self.clock = clock
        self.sleep = sleep
        self.network_requests = 0
        self._last: float | None = None

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode()).hexdigest()
        return self.cache_dir / digest[:2] / digest

    def is_cached(self, url: str) -> bool:
        return self.path_for(url).exists()

    def get(self, url: str) -> bytes:
        path = self.path_for(url)
        if path.exists():
            return path.read_bytes()
        if self._last is not None:
            wait = self.min_interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        try:
            body = self.transport(url)
        except (OSError, http.client.HTTPException) as exc:
            raise FetchError(url, exc) from exc
        self._last = self.clock()
        self.network_requests += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(path)
        return body
