from __future__ import annotations

import base64
from decimal import Decimal
import json
import logging
from pathlib import Path

from app.adapters.base import BaseStoreAdapter
from app.core.config import AppConfig
from app.core.exceptions import ParseError
from app.models import NormalizedProduct, ProductQuery, StoreResult
from app.utils.http import HttpClient
from app.utils.parsing import parse_price

LOGGER = logging.getLogger(__name__)


class KrogerAdapter(BaseStoreAdapter):
    def __init__(
        self,
        config: AppConfig | None = None,
        data_path: Path | None = None,
        http_client: HttpClient | None = None,
    ) -> None:
        self._config = config or AppConfig()
        self._data_path = data_path or Path(__file__).resolve().parent / "data" / "kroger_products.json"
        self._http_client = http_client or HttpClient(
            headers={
                "Accept": "application/json",
                "User-Agent": self._config.user_agent,
            },
            timeout=self._config.request_timeout,
            retry_count=self._config.retry_count,
            rate_limit_delay=self._config.rate_limit_delay,
        )
        self._access_token: str | None = None

    def search_products(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        LOGGER.debug("Searching Kroger catalog for query=%r location=%r", query.query, location or query.location)
        if self._should_use_live_api():
            return self._search_products_live(query, location)
        try:
            payload = self._load_payload()
        except FileNotFoundError:
            LOGGER.warning("Kroger catalog file not found: %s", self._data_path)
            return []
        except json.JSONDecodeError:
            LOGGER.exception("Kroger catalog file is malformed JSON")
            return []

        normalized_query = query.query.strip().lower()
        requested_location = location or query.location
        results: list[StoreResult] = []

        for item in payload:
            if not isinstance(item, dict):
                LOGGER.warning("Skipping malformed Kroger item: expected object, got %r", item)
                continue

            product_name = str(item.get("product_name", "")).strip()
            searchable_text = " ".join(
                value
                for value in [
                    product_name,
                    str(item.get("brand", "")).strip(),
                    str(item.get("quantity_size", "")).strip(),
                ]
                if value
            ).lower()

            if normalized_query and normalized_query not in searchable_text:
                continue

            item_location = self._resolve_location(item, requested_location)
            if requested_location and item_location is None:
                continue

            results.append(
                StoreResult(
                    store=self.get_store_name(),
                    raw_result=item,
                    location=item_location,
                )
            )

        LOGGER.debug("Kroger returned %s raw matches", len(results))
        return results

    def normalize_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        if self._looks_like_live_product(payload):
            return self._normalize_live_result(raw_result)

        product_name = str(payload.get("product_name", "")).strip()
        if not product_name:
            raise ParseError("Kroger result missing product_name")
        LOGGER.debug("Normalizing Kroger product %r", product_name)

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._optional_text(payload.get("brand")),
            price=self._parse_decimal(payload.get("price")),
            unit_price=self._parse_decimal(payload.get("unit_price")),
            quantity_size=self._optional_text(payload.get("quantity_size")),
            upc=self._optional_text(payload.get("upc")),
            sku_model_number=self._optional_text(payload.get("sku_model_number")),
            url=self._optional_text(payload.get("url")),
            availability=self._optional_text(payload.get("availability")) or "unknown",
            location=raw_result.location,
            timestamp=raw_result.timestamp,
        )

    def get_store_name(self) -> str:
        return "kroger"

    def _search_products_live(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        access_token = self._get_access_token()
        params = {
            "filter.term": query.query,
            "filter.limit": str(self._config.kroger_search_limit),
        }
        requested_location = location or query.location
        if requested_location:
            params["filter.zipCode.near"] = requested_location

        response = self._http_client.get(
            f"{self._config.kroger_api_base_url.rstrip('/')}/products",
            headers={"Authorization": f"Bearer {access_token}"},
            params=params,
        )
        payload = response.json()
        data = payload.get("data", [])
        if not isinstance(data, list):
            LOGGER.warning("Kroger live response payload missing data list")
            return []

        results = [
            StoreResult(
                store=self.get_store_name(),
                raw_result=item,
                location=requested_location,
            )
            for item in data
            if isinstance(item, dict)
        ]
        LOGGER.debug("Kroger live API returned %s raw matches", len(results))
        return results

    def _normalize_live_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        product_name = self._optional_text(payload.get("description"))
        if product_name is None:
            raise ParseError("Kroger live result missing description")
        LOGGER.debug("Normalizing live Kroger product %r", product_name)

        first_item = self._first_item(payload)
        price = self._extract_live_price(first_item)
        unit_price = self._extract_live_unit_price(first_item)
        sku_model_number = self._optional_text(payload.get("productId"))
        if sku_model_number is None and isinstance(first_item, dict):
            sku_model_number = self._optional_text(first_item.get("itemId"))
        availability = self._extract_live_availability(first_item)
        quantity_size = self._optional_text(first_item.get("size")) if isinstance(first_item, dict) else None
        product_url = self._optional_text(payload.get("productPageURI"))

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._optional_text(payload.get("brand")),
            price=price,
            unit_price=unit_price,
            quantity_size=quantity_size,
            upc=self._optional_text(payload.get("upc")),
            sku_model_number=sku_model_number,
            url=product_url,
            availability=availability or "unknown",
            location=raw_result.location,
            timestamp=raw_result.timestamp,
        )

    def _load_payload(self) -> list[dict[str, object]]:
        LOGGER.debug("Loading Kroger catalog from %s", self._data_path)
        with self._data_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise json.JSONDecodeError("Expected list payload", doc=str(payload), pos=0)
        return payload

    def _optional_text(self, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    def _parse_decimal(self, value: object) -> Decimal | None:
        text = self._optional_text(value)
        if text is None:
            return None
        try:
            return parse_price(text)
        except ParseError:
            LOGGER.warning("Unable to parse Kroger decimal value: %r", value)
            return None

    def _resolve_location(self, item: dict[str, object], requested_location: str | None) -> str | None:
        available_locations = item.get("locations")
        if isinstance(available_locations, list) and requested_location:
            allowed_locations = [str(value) for value in available_locations]
            if requested_location in allowed_locations:
                return requested_location
            return None
        return requested_location or self._optional_text(item.get("location"))

    def _should_use_live_api(self) -> bool:
        if not self._config.use_live_kroger_api:
            return False
        if self._config.kroger_client_id and self._config.kroger_client_secret:
            return True
        LOGGER.warning("Live Kroger API is enabled but credentials are not configured; falling back to local catalog")
        return False

    def _get_access_token(self) -> str:
        if self._access_token is not None:
            return self._access_token

        client_id = self._config.kroger_client_id
        client_secret = self._config.kroger_client_secret
        if not client_id or not client_secret:
            raise ParseError("Kroger API credentials are not configured")

        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
        response = self._http_client.post_form(
            f"{self._config.kroger_api_base_url.rstrip('/')}/connect/oauth2/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "client_credentials",
                "scope": self._config.kroger_scope,
            },
        )
        payload = response.json()
        access_token = self._optional_text(payload.get("access_token")) if isinstance(payload, dict) else None
        if access_token is None:
            raise ParseError("Kroger token response missing access_token")
        self._access_token = access_token
        return access_token

    def _looks_like_live_product(self, payload: dict[str, object]) -> bool:
        return "description" in payload or "items" in payload or "productId" in payload

    def _first_item(self, payload: dict[str, object]) -> dict[str, object]:
        items = payload.get("items")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    return item
        return {}

    def _extract_live_price(self, item: dict[str, object]) -> Decimal | None:
        price_node = item.get("price")
        if not isinstance(price_node, dict):
            return None
        promo_price = self._parse_decimal(price_node.get("promo"))
        regular_price = self._parse_decimal(price_node.get("regular"))
        return promo_price or regular_price

    def _extract_live_unit_price(self, item: dict[str, object]) -> Decimal | None:
        price_node = item.get("price")
        if not isinstance(price_node, dict):
            return None
        return self._parse_decimal(price_node.get("unit"))

    def _extract_live_availability(self, item: dict[str, object]) -> str | None:
        fulfillment = item.get("fulfillment")
        if isinstance(fulfillment, list):
            for option in fulfillment:
                if not isinstance(option, dict):
                    continue
                availability = self._optional_text(option.get("availability"))
                if availability:
                    return availability
        return None
