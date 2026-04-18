from __future__ import annotations

import time

import httpx

from app.core.exceptions import RequestError, StoreBlockedError
from app.utils.retry import with_retries


class HttpClient:
    def __init__(
        self,
        *,
        headers: dict[str, str] | None = None,
        timeout: float = 10.0,
        retry_count: int = 3,
        rate_limit_delay: float = 0.0,
        backoff_seconds: float = 0.5,
    ) -> None:
        self._headers = headers or {}
        self._timeout = timeout
        self._retry_count = retry_count
        self._rate_limit_delay = rate_limit_delay
        self._backoff_seconds = backoff_seconds
        self._last_request_at: float | None = None

    def get(self, url: str, headers: dict[str, str] | None = None, params: dict[str, str] | None = None) -> httpx.Response:
        return with_retries(
            lambda: self._request("GET", url, headers=headers, params=params),
            retry_count=self._retry_count,
            backoff_seconds=self._backoff_seconds,
            retry_exceptions=(RequestError,),
        )

    def post_form(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        return with_retries(
            lambda: self._request("POST", url, headers=headers, data=data),
            retry_count=self._retry_count,
            backoff_seconds=self._backoff_seconds,
            retry_exceptions=(RequestError,),
        )

    def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        self._apply_rate_limit()
        merged_headers = {**self._headers, **(headers or {})}

        try:
            with httpx.Client(headers=merged_headers, timeout=self._timeout) as client:
                response = client.request(method, url, params=params, data=data)
        except httpx.HTTPError as exc:
            raise RequestError(str(exc)) from exc

        self._last_request_at = time.monotonic()
        if response.status_code in {401, 403, 429}:
            raise StoreBlockedError(f"Store blocked request with status {response.status_code}")
        if response.is_error:
            raise RequestError(f"HTTP request failed with status {response.status_code}")
        return response

    def _apply_rate_limit(self) -> None:
        if self._last_request_at is None or self._rate_limit_delay <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        remaining = self._rate_limit_delay - elapsed
        if remaining > 0:
            time.sleep(remaining)


def build_client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)
