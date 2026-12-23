"""Guarded HTTP client for public market-data sources.

- Only allow-listed hosts are contacted.
- Timeouts, bounded retries with backoff, and Retry-After are handled.
- 401/403/404 are not retried.
- Error messages are plain and carry a machine code.
- No credentials are logged.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

ALLOWED_HOSTS_DEFAULT = {
    "nsearchives.nseindia.com",
    "www.nseindia.com",
    "nseindia.com",
    "api.coindcx.com",
    "coindcx.com",
    "api.coingecko.com",
    "query1.finance.yahoo.com",
    "query2.finance.yahoo.com",
    "public.coindcx.com",
    "news.google.com",
    "www.amfiindia.com",
    "amfiindia.com",
    "portal.amfiindia.com",
    "www.nseindia.in",
}
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
USER_AGENT = "AstraMarket/0.1 (personal learning tool; contact: local user)"


class SourceHttpError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Budget:
    """Token-bucket style limit: max `limit` requests per `window_seconds`."""

    limit: int
    window_seconds: float
    clock: Callable[[], float] = time.monotonic
    _times: list[float] = field(default_factory=list)

    def acquire(self) -> None:
        now = self.clock()
        self._times = [t for t in self._times if now - t < self.window_seconds]
        if len(self._times) >= self.limit:
            raise SourceHttpError("LOCAL_BUDGET_EXCEEDED", "Local request budget reached. Try again later.")
        self._times.append(now)


class GuardedHttpClient:
    def __init__(
        self,
        *,
        allowed_hosts: set[str] | None = None,
        timeout: float = 15.0,
        max_retries: int = 2,
        backoff_base: float = 0.5,
        budget: Budget | None = None,
        sleep: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
        verify: bool = True,
        follow_redirects: bool = False,
    ):
        self.allowed_hosts = set(allowed_hosts or ALLOWED_HOSTS_DEFAULT)
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.budget = budget
        self.sleep = sleep
        self.verify = verify
        self.follow_redirects = follow_redirects
        self._client = httpx.Client(timeout=timeout, follow_redirects=follow_redirects, transport=transport, headers={"User-Agent": USER_AGENT}, verify=verify)

    def close(self) -> None:
        self._client.close()

    def _check_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https":
            raise SourceHttpError("HTTPS_REQUIRED", "Only HTTPS sources are allowed")
        if parsed.hostname not in self.allowed_hosts:
            raise SourceHttpError("HOST_NOT_ALLOWED", f"This source is not on the allowed list: {parsed.hostname}")
        if parsed.username or parsed.password:
            raise SourceHttpError("BAD_URL", "Credentials in a URL are not allowed")

    def get(self, url: str, *, headers: dict[str, str] | None = None, params: dict[str, Any] | None = None) -> httpx.Response:
        self._check_url(url)
        attempts = 0
        while True:
            if self.budget is not None:
                self.budget.acquire()
            try:
                resp = self._client.get(url, headers=headers, params=params)
            except httpx.TimeoutException as exc:
                if attempts >= self.max_retries:
                    raise SourceHttpError("TIMEOUT", "The source did not answer in time") from exc
                self.sleep(self.backoff_base * (2 ** attempts))
                attempts += 1
                continue
            except httpx.HTTPError as exc:
                if attempts >= self.max_retries:
                    raise SourceHttpError("CONNECTION_ERROR", "Could not connect to the source") from exc
                self.sleep(self.backoff_base * (2 ** attempts))
                attempts += 1
                continue
            if resp.status_code in RETRYABLE_STATUS:
                if attempts >= self.max_retries:
                    raise SourceHttpError("SOURCE_BUSY", f"The source returned status {resp.status_code}", resp.status_code)
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else self.backoff_base * (2 ** attempts)
                except ValueError:
                    wait = self.backoff_base * (2 ** attempts)
                self.sleep(min(max(wait, 0.0), 60.0))
                attempts += 1
                continue
            if resp.status_code in (401, 403, 404):
                raise SourceHttpError("SOURCE_NOT_FOUND_OR_DENIED", f"The source returned status {resp.status_code}", resp.status_code)
            if resp.status_code >= 400:
                raise SourceHttpError("SOURCE_ERROR", f"The source returned status {resp.status_code}", resp.status_code)
            return resp
