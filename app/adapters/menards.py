from __future__ import annotations

from decimal import Decimal
import logging
from pathlib import Path

from app.adapters.base import BaseStoreAdapter
from app.adapters.local_catalog import LocalCatalogAdapterSupport
from app.core.exceptions import ParseError
from app.models import NormalizedProduct, ProductQuery, StoreResult
from app.utils.parsing import parse_price

LOGGER = logging.getLogger(__name__)


class MenardsAdapter(BaseStoreAdapter):
    def __init__(self, data_path: Path | None = None) -> None:
        self._support = LocalCatalogAdapterSupport(
            data_path or Path(__file__).resolve().parent / "data" / "menards_products.json"
        )

    def search_products(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        LOGGER.debug("Searching Menards catalog for query=%r location=%r", query.query, location or query.location)
        payload = self._support.load_catalog()
        matches = self._support.filter_catalog(
            payload,
            query=query.query,
            location=location or query.location,
            fields=["product_name", "brand", "quantity_size", "sku_model_number"],
        )
        resolved_location = location or query.location
        LOGGER.debug("Menards returned %s raw matches", len(matches))
        return [
            StoreResult(store=self.get_store_name(), raw_result=item, location=resolved_location)
            for item in matches
        ]

    def normalize_result(self, raw_result: StoreResult) -> NormalizedProduct:
        payload = raw_result.raw_result
        product_name = self._support.optional_text(payload.get("product_name"))
        if product_name is None:
            raise ParseError("Menards result missing product_name")
        LOGGER.debug("Normalizing Menards product %r", product_name)

        return NormalizedProduct(
            store=self.get_store_name(),
            product_name=product_name,
            brand=self._support.optional_text(payload.get("brand")),
            price=self._resolve_price(payload),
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
        return "menards"

    def _resolve_price(self, payload: dict[str, object]) -> Decimal | None:
        rebate_price = parse_price(self._support.optional_text(payload.get("rebate_price")))
        sale_price = parse_price(self._support.optional_text(payload.get("sale_price")))
        base_price = parse_price(self._support.optional_text(payload.get("base_price")))
        LOGGER.debug(
            "Resolved Menards price rebate=%r sale=%r base=%r",
            rebate_price,
            sale_price,
            base_price,
        )
        return rebate_price or sale_price or base_price
