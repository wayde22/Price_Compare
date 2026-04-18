from __future__ import annotations

import base64
import logging
from pathlib import Path
from uuid import uuid4

from app.adapters.base import BaseStoreAdapter
from app.adapters.local_catalog import LocalCatalogAdapterSupport
from app.core.config import AppConfig
from app.core.exceptions import ParseError
from app.models import NormalizedProduct, ProductQuery, StoreResult
from app.utils.http import HttpClient
from app.utils.parsing import parse_price

LOGGER = logging.getLogger(__name__)


class WalmartAdapter(BaseStoreAdapter):
    def __init__(
        self,
        config: AppConfig | None = None,
        data_path: Path | None = None,
        http_client: HttpClient | None = None,
    ) -> None:
        self._config = config or AppConfig()
        self._support = LocalCatalogAdapterSupport(
            data_path or Path(__file__).resolve().parent / "data" / "walmart_products.json"
        )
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
        LOGGER.debug("Searching Walmart catalog for query=%r location=%r", query.query, location or query.location)
        if self._should_use_live_api():
            return self._search_products_live(query, location)
        payload = self._support.load_catalog()
        matches = self._support.filter_catalog(
            payload,
            query=query.query,
            location=location or query.location,
            fields=["product_name", "brand", "quantity_size", "sku_model_number"],
        )
        resolved_location = location or query.location
        LOGGER.debug("Walmart returned %s raw matches", len(matches))
        return [
            StoreResult(store=self.get_store_name(), raw_result=item, location=resolved_location)
            for item in matches
        ]

    def normalize_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        if self._looks_like_live_product(payload):
            return self._normalize_live_result(raw_result)
        product_name = self._support.optional_text(payload.get("product_name"))
        if product_name is None:
            raise ParseError("Walmart result missing product_name")
        LOGGER.debug("Normalizing Walmart product %r", product_name)

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._support.optional_text(payload.get("brand")),
            price=parse_price(self._support.optional_text(payload.get("price"))),
            unit_price=parse_price(self._support.optional_text(payload.get("unit_price"))),
            quantity_size=self._support.optional_text(payload.get("quantity_size")),
            upc=self._support.optional_text(payload.get("upc")),
            sku_model_number=self._support.optional_text(payload.get("sku_model_number")),
            url=self._support.optional_text(payload.get("url")),
            availability=self._support.optional_text(payload.get("availability")) or "unknown",
            location=raw_result.location,
            timestamp=raw_result.timestamp,
        )

    def get_store_name(self) -> str:
        return "walmart"

    def _search_products_live(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        access_token = self._get_access_token()
        requested_location = location or query.location
        params = {
            "query": query.query,
        }
        if self._config.walmart_search_limit > 0:
            params["limit"] = str(self._config.walmart_search_limit)

        response = self._http_client.get(
            f"{self._config.walmart_api_base_url.rstrip('/')}/items/walmart/search",
            headers={
                "WM_SEC.ACCESS_TOKEN": access_token,
                "WM_QOS.CORRELATION_ID": str(uuid4()),
            },
            params=params,
        )
        payload = response.json()
        items = payload.get("items", [])
        if not isinstance(items, list):
            LOGGER.warning("Walmart live response payload missing items list")
            return []
        results = [
            StoreResult(store=self.get_store_name(), raw_result=item, location=requested_location)
            for item in items
            if isinstance(item, dict)
        ]
        LOGGER.debug("Walmart live API returned %s raw matches", len(results))
        return results

    def _normalize_live_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        product_name = self._support.optional_text(payload.get("productName") or payload.get("title"))
        if product_name is None:
            raise ParseError("Walmart live result missing productName")
        LOGGER.debug("Normalizing Walmart live product %r", product_name)

        availability = self._support.optional_text(payload.get("availabilityStatus"))
        if availability is None:
            availability = "marketplace" if payload.get("isMarketPlaceItem") else None

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._support.optional_text(payload.get("brand")),
            price=parse_price(self._support.optional_text(payload.get("price"))),
            unit_price=None,
            quantity_size=self._support.optional_text(payload.get("size")),
            upc=self._support.optional_text(payload.get("upc")),
            sku_model_number=(
                self._support.optional_text(payload.get("itemId"))
                or self._support.optional_text(payload.get("sku"))
            ),
            url=self._support.optional_text(payload.get("productPageUrl")),
            availability=availability or "unknown",
            location=raw_result.location,
            timestamp=raw_result.timestamp,
        )

    def _get_access_token(self) -> str:
        if self._access_token is not None:
            return self._access_token

        client_id = self._config.walmart_client_id
        client_secret = self._config.walmart_client_secret
        if not client_id or not client_secret:
            raise ParseError("Walmart API credentials are not configured")

        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
        response = self._http_client.post_form(
            f"{self._config.walmart_api_base_url.rstrip('/')}/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials"},
        )
        payload = response.json()
        access_token = self._support.optional_text(payload.get("access_token")) if isinstance(payload, dict) else None
        if access_token is None:
            raise ParseError("Walmart token response missing access_token")
        self._access_token = access_token
        return access_token

    def _should_use_live_api(self) -> bool:
        if not self._config.use_live_walmart_api:
            return False
        if self._config.walmart_client_id and self._config.walmart_client_secret:
            return True
        LOGGER.warning("Live Walmart API is enabled but credentials are not configured; falling back to local catalog")
        return False

    def _looks_like_live_product(self, payload: dict[str, object]) -> bool:
        return "productName" in payload or "title" in payload or "itemId" in payload
