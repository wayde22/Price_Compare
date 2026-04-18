from __future__ import annotations

import logging
from pathlib import Path

from app.adapters.base import BaseStoreAdapter
from app.adapters.local_catalog import LocalCatalogAdapterSupport
from app.core.exceptions import ParseError
from app.models import NormalizedProduct, ProductQuery, StoreResult
from app.utils.parsing import parse_price

LOGGER = logging.getLogger(__name__)


class HomeDepotAdapter(BaseStoreAdapter):
    def __init__(self, data_path: Path | None = None) -> None:
        self._support = LocalCatalogAdapterSupport(
            data_path or Path(__file__).resolve().parent / "data" / "home_depot_products.json"
        )

    def search_products(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        LOGGER.debug("Searching Home Depot catalog for query=%r location=%r", query.query, location or query.location)
        payload = self._support.load_catalog()
        matches = self._support.filter_catalog(
            payload,
            query=query.query,
            location=location or query.location,
            fields=["product_name", "brand", "model_number", "sku_model_number"],
        )
        resolved_location = location or query.location
        LOGGER.debug("Home Depot returned %s raw matches", len(matches))
        return [
            StoreResult(store=self.get_store_name(), raw_result=item, location=resolved_location)
            for item in matches
        ]

    def normalize_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        product_name = self._support.optional_text(payload.get("product_name"))
        if product_name is None:
            raise ParseError("Home Depot result missing product_name")
        LOGGER.debug("Normalizing Home Depot product %r", product_name)

        model_or_sku = (
            self._support.optional_text(payload.get("model_number"))
            or self._support.optional_text(payload.get("sku_model_number"))
        )

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._support.optional_text(payload.get("brand")),
            price=parse_price(self._support.optional_text(payload.get("price"))),
            unit_price=parse_price(self._support.optional_text(payload.get("unit_price"))),
            quantity_size=self._support.optional_text(payload.get("quantity_size")),
            upc=self._support.optional_text(payload.get("upc")),
            sku_model_number=model_or_sku,
            url=self._support.optional_text(payload.get("url")),
            availability=self._support.optional_text(payload.get("availability")) or "unknown",
            location=raw_result.location,
            timestamp=raw_result.timestamp,
        )

    def get_store_name(self) -> str:
        return "home_depot"
