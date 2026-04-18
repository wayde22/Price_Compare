from __future__ import annotations

import logging

from app.adapters.base import BaseStoreAdapter
from app.adapters.home_depot import HomeDepotAdapter
from app.adapters.kroger import KrogerAdapter
from app.adapters.menards import MenardsAdapter
from app.adapters.walmart import WalmartAdapter
from app.core.config import AppConfig
from app.core.exceptions import ParseError
from app.models import NormalizedProduct, ProductQuery


LOGGER = logging.getLogger(__name__)


class AdapterRegistry:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._adapters: dict[str, BaseStoreAdapter] = {
            "walmart": WalmartAdapter(config=config),
            "kroger": KrogerAdapter(config=config),
            "home_depot": HomeDepotAdapter(),
            "menards": MenardsAdapter(),
        }

    def get_enabled_adapters(self) -> list[BaseStoreAdapter]:
        enabled_names = set(self._config.enabled_stores)
        return [adapter for name, adapter in self._adapters.items() if name in enabled_names]

    def collect_products(self, query: ProductQuery) -> tuple[list[NormalizedProduct], dict[str, str]]:
        products: list[NormalizedProduct] = []
        failures: dict[str, str] = {}
        LOGGER.debug("Collecting products for query=%r location=%r", query.query, query.location)

        for adapter in self.get_enabled_adapters():
            store_name = adapter.get_store_name()
            try:
                LOGGER.debug("Running adapter for store %s", store_name)
                raw_results = adapter.search_products(query, query.location)
                LOGGER.debug("Adapter %s returned %s raw results", store_name, len(raw_results))
                for raw_result in raw_results:
                    try:
                        products.append(adapter.normalize_result(raw_result))
                    except ParseError as exc:
                        LOGGER.warning("Skipping malformed %s result: %s", store_name, exc)
            except Exception as exc:
                LOGGER.exception("Adapter failed for store %s", store_name)
                failures[store_name] = str(exc)

        LOGGER.debug("Collected %s normalized products with %s failures", len(products), len(failures))
        return products, failures
