from __future__ import annotations

from decimal import Decimal

from app.adapters import AdapterRegistry
from app.core.config import AppConfig
from app.models import (
    ComparisonGroup,
    MatchConfidence,
    NormalizedProduct,
    PriceAlert,
    PriceChange,
    PriceComparisonResult,
    PriceHistorySummary,
    ProductQuery,
    PriceSnapshot,
)
from app.services.matching_service import MatchingService
from app.storage.repository import PriceRepository


class ComparisonService:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._matching_service = MatchingService()
        self._repository = PriceRepository(config.database_path)
        self._adapter_registry = AdapterRegistry(config)

    def compare(self, query: str, zip_code: str | None, products: list[NormalizedProduct] | None = None) -> PriceComparisonResult:
        product_query = ProductQuery(query=query, location=zip_code)
        store_failures: dict[str, str] = {}
        if products is None:
            resolved_products, store_failures = self._adapter_registry.collect_products(product_query)
        else:
            resolved_products = products
        if not products:
            products = resolved_products

        matches = self._matching_service.match_products(products)
        groups = [self._build_group(index, match.products, match.confidence) for index, match in enumerate(matches, start=1)]
        cheapest_product = self._find_cheapest_product(products)
        price_changes = self._build_price_changes(products)
        alerts = self._build_alerts(products, query, zip_code)
        result = PriceComparisonResult(
            query=product_query,
            products=products,
            snapshots=self._build_snapshots(products),
            groups=groups,
            cheapest_product=cheapest_product,
            store_failures=store_failures,
            price_changes=price_changes,
            alerts=alerts,
        )
        self._persist_result(result)
        result.history_summary = self._build_history_summary(cheapest_product)
        return result

    def _build_group(
        self,
        index: int,
        products: list[NormalizedProduct],
        confidence: MatchConfidence,
    ) -> ComparisonGroup:
        cheapest = self._find_cheapest_product(products)
        most_expensive = self._find_most_expensive_product(products)
        price_difference = None
        if cheapest is not None and most_expensive is not None and cheapest.price is not None and most_expensive.price is not None:
            price_difference = most_expensive.price - cheapest.price

        return ComparisonGroup(
            group_key=f"group-{index}",
            matched_products=products,
            confidence=confidence,
            cheapest_product=cheapest,
            price_difference=price_difference,
        )

    def _build_snapshots(self, products: list[NormalizedProduct]) -> list[PriceSnapshot]:
        return [
            PriceSnapshot(
                store=product.store,
                product_name=product.product_name,
                price=product.price,
                unit_price=product.unit_price,
                location=product.location,
                timestamp=product.timestamp,
            )
            for product in products
        ]

    def _find_cheapest_product(self, products: list[NormalizedProduct]) -> NormalizedProduct | None:
        priced_products = [product for product in products if product.price is not None]
        if not priced_products:
            return None
        return min(priced_products, key=lambda product: product.price or Decimal("0"))

    def _find_most_expensive_product(self, products: list[NormalizedProduct]) -> NormalizedProduct | None:
        priced_products = [product for product in products if product.price is not None]
        if not priced_products:
            return None
        return max(priced_products, key=lambda product: product.price or Decimal("0"))

    def _persist_result(self, result: PriceComparisonResult) -> None:
        search_id = self._repository.save_search(result.query.query, result.query.location)
        comparison_run_id = self._repository.save_comparison_run(search_id, result.cheapest_product)
        self._repository.save_product_results(search_id, result.products, comparison_run_id)

    def _build_price_changes(self, products: list[NormalizedProduct]) -> list[PriceChange]:
        changes: list[PriceChange] = []
        for product in products:
            previous = self._repository.get_previous_price_for_store(product.product_name, product.store)
            previous_price = self._parse_decimal_text(previous["price"]) if previous is not None else None
            current_price = product.price
            if previous_price is None and current_price is None:
                continue
            change_amount = None
            if previous_price is not None and current_price is not None:
                change_amount = current_price - previous_price
            changes.append(
                PriceChange(
                    product_name=product.product_name,
                    store=product.store,
                    previous_price=previous_price,
                    current_price=current_price,
                    change_amount=change_amount,
                )
            )
        return changes

    def _build_alerts(self, products: list[NormalizedProduct], query: str, zip_code: str | None) -> list[PriceAlert]:
        alerts: list[PriceAlert] = []
        for watchlist_entry in self._repository.get_watchlist_queries():
            if watchlist_entry["query"] != query or watchlist_entry["location"] != zip_code:
                continue
            threshold = self._parse_decimal_text(watchlist_entry["target_price"])
            if threshold is None:
                continue
            for product in products:
                if product.price is None:
                    continue
                if product.price <= threshold:
                    alerts.append(
                        PriceAlert(
                            product_name=product.product_name,
                            store=product.store,
                            current_price=product.price,
                            threshold_price=threshold,
                        )
                    )
        return alerts

    def _build_history_summary(self, cheapest_product: NormalizedProduct | None) -> PriceHistorySummary | None:
        if cheapest_product is None:
            return None
        lowest = self._repository.get_lowest_price(cheapest_product.product_name)
        last_known = self._repository.get_last_known_prices_by_store(cheapest_product.product_name)
        return PriceHistorySummary(
            product_name=cheapest_product.product_name,
            historical_lowest_price=self._parse_decimal_text(lowest["price"]) if lowest is not None else None,
            historical_lowest_store=str(lowest["store"]) if lowest is not None and lowest["store"] is not None else None,
            last_known_prices_by_store={
                store: self._parse_decimal_text(price)
                for store, price in last_known.items()
            },
        )

    def _parse_decimal_text(self, value: object) -> Decimal | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        return Decimal(text)
