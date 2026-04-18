from datetime import UTC, datetime

from app.adapters import AdapterRegistry
from app.adapters.base import BaseStoreAdapter
from app.adapters.home_depot import HomeDepotAdapter
from app.adapters.menards import MenardsAdapter
from app.adapters.walmart import WalmartAdapter
from app.core.config import AppConfig
from app.models import NormalizedProduct, ProductQuery, StoreResult


def test_base_store_adapter_is_reusable() -> None:
    adapter: BaseStoreAdapter = WalmartAdapter()
    query = ProductQuery(query="drill", location="60601")

    results = adapter.search_products(query, query.location)
    normalized = adapter.normalize_result(
        StoreResult(
            store=adapter.get_store_name(),
            raw_result={
                "product_name": "DeWalt 20V Cordless Drill Driver Kit",
                "price": "99.00",
            },
            location="60601",
            timestamp=datetime.now(UTC),
        )
    )

    assert results
    assert isinstance(normalized, NormalizedProduct)
    assert normalized.store == "walmart"
    assert adapter.get_store_name() == "walmart"


def test_adapter_registry_respects_enabled_store_config() -> None:
    registry = AdapterRegistry(AppConfig(enabled_stores=["kroger", "menards"]))

    enabled_names = [adapter.get_store_name() for adapter in registry.get_enabled_adapters()]

    assert enabled_names == ["kroger", "menards"]


def test_home_depot_and_menards_follow_consistent_structure() -> None:
    home_depot = HomeDepotAdapter()
    menards = MenardsAdapter()
    query = ProductQuery(query="drill", location="60601")

    hd_results = home_depot.search_products(query, query.location)
    mn_results = menards.search_products(query, query.location)

    assert hd_results
    assert mn_results
    assert home_depot.normalize_result(hd_results[0]).sku_model_number == "DCD771C2"
    assert str(menards.normalize_result(mn_results[0]).price) == "89.99"
