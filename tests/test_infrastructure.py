from __future__ import annotations

from decimal import Decimal

import httpx
from bs4 import BeautifulSoup

from app.core.exceptions import ParseError, RequestError, StoreBlockedError
from app.utils.http import HttpClient
from app.utils.parsing import parse_price, safe_attr, safe_text, select_all, select_one
from app.utils.retry import with_retries


def test_retry_logic_retries_transient_failures() -> None:
    attempts = {"count": 0}

    def flaky_operation() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise RequestError("temporary failure")
        return "ok"

    result = with_retries(flaky_operation, retry_count=3, backoff_seconds=0.0, retry_exceptions=(RequestError,))

    assert result == "ok"
    assert attempts["count"] == 3


def test_html_parsing_helpers_extract_text_and_attributes() -> None:
    soup = BeautifulSoup(
        """
        <div class="product">
          <span class="name">Paper Towels</span>
          <a class="link" href="/item/123">View</a>
        </div>
        """,
        "html.parser",
    )

    product = select_one(soup, ".product")

    assert product is not None
    assert safe_text(product, ".name") == "Paper Towels"
    assert safe_attr(product, ".link", "href") == "/item/123"
    assert len(select_all(soup, ".product")) == 1


def test_price_parsing_helper_parses_currency_and_raises_cleanly() -> None:
    assert parse_price("$10.99") == Decimal("10.99")

    try:
        parse_price("not-a-price")
    except ParseError as exc:
        assert "Unable to parse price" in str(exc)
    else:
        raise AssertionError("Expected ParseError for invalid price")


def test_http_client_wraps_request_failures(mocker) -> None:
    mock_client = mocker.MagicMock()
    mock_client.__enter__.return_value.request.side_effect = httpx.ConnectError("boom")
    mocker.patch("app.utils.http.httpx.Client", return_value=mock_client)

    client = HttpClient(timeout=1.0, retry_count=0)

    try:
        client.get("https://example.com")
    except RequestError as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("Expected RequestError")


def test_http_client_wraps_timeout_failures(mocker) -> None:
    mock_client = mocker.MagicMock()
    mock_client.__enter__.return_value.request.side_effect = httpx.ReadTimeout("timed out")
    mocker.patch("app.utils.http.httpx.Client", return_value=mock_client)

    client = HttpClient(timeout=1.0, retry_count=0)

    try:
        client.get("https://example.com")
    except RequestError as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("Expected RequestError")


def test_http_client_raises_store_blocked_error_for_block_status(mocker) -> None:
    response = httpx.Response(status_code=429, request=httpx.Request("GET", "https://example.com"))
    mock_client = mocker.MagicMock()
    mock_client.__enter__.return_value.request.return_value = response
    mocker.patch("app.utils.http.httpx.Client", return_value=mock_client)

    client = HttpClient(timeout=1.0, retry_count=0)

    try:
        client.get("https://example.com")
    except StoreBlockedError as exc:
        assert "429" in str(exc)
    else:
        raise AssertionError("Expected StoreBlockedError")


def test_html_parsing_helpers_handle_invalid_html_gracefully() -> None:
    soup = BeautifulSoup("<div><span>Broken", "html.parser")

    assert select_one(soup, ".missing") is None
    assert safe_text(soup, ".missing", default="fallback") == "fallback"
    assert safe_attr(soup, ".missing", "href", default="fallback") == "fallback"


def test_http_client_can_post_form_data(mocker) -> None:
    response = httpx.Response(status_code=200, request=httpx.Request("POST", "https://example.com"))
    mock_client = mocker.MagicMock()
    mock_client.__enter__.return_value.request.return_value = response
    patched_client = mocker.patch("app.utils.http.httpx.Client", return_value=mock_client)

    client = HttpClient(timeout=1.0, retry_count=0)
    result = client.post_form(
        "https://example.com",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials"},
    )

    assert result.status_code == 200
    patched_client.return_value.__enter__.return_value.request.assert_called_once_with(
        "POST",
        "https://example.com",
        params=None,
        data={"grant_type": "client_credentials"},
    )
