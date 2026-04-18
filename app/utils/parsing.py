from __future__ import annotations

from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup, Tag

from app.core.exceptions import ParseError


def select_one(node: BeautifulSoup | Tag, selector: str) -> Tag | None:
    return node.select_one(selector)


def select_all(node: BeautifulSoup | Tag, selector: str) -> list[Tag]:
    return list(node.select(selector))


def safe_text(node: BeautifulSoup | Tag | None, selector: str | None = None, default: str | None = None) -> str | None:
    target = node
    if selector is not None and node is not None:
        target = node.select_one(selector)
    if target is None:
        return default
    text = target.get_text(strip=True)
    return text or default


def safe_attr(
    node: BeautifulSoup | Tag | None,
    selector: str | None,
    attribute: str,
    default: str | None = None,
) -> str | None:
    target = node
    if selector is not None and node is not None:
        target = node.select_one(selector)
    if target is None:
        return default
    value = target.get(attribute)
    if value is None:
        return default
    normalized = str(value).strip()
    return normalized or default


def parse_price(value: str | None) -> Decimal | None:
    if value is None:
        return None
    cleaned = value.replace("$", "").replace(",", "").strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ParseError(f"Unable to parse price: {value!r}") from exc
