from decimal import Decimal

from app.core.config import AppConfig
from app.models import MatchConfidence, NormalizedProduct, PriceComparisonResult, PriceSnapshot, ProductQuery
from app.services.comparison_service import ComparisonService


def test_price_comparison_result_validates_nested_models() -> None:
    result = PriceComparisonResult(
        query=ProductQuery(query="milk", location="60601"),
        products=[
            NormalizedProduct(
                store="walmart",
                product_name="Whole Milk",
                price=Decimal("3.99"),
                unit_price=Decimal("0.06"),
                quantity_size="64 fl oz",
                availability="in_stock",
                location="60601",
            )
        ],
        snapshots=[
            PriceSnapshot(
                store="walmart",
                product_name="Whole Milk",
                price=Decimal("3.99"),
                unit_price=Decimal("0.06"),
                location="60601",
            )
        ],
    )

    assert result.query.query == "milk"
    assert result.products[0].product_name == "Whole Milk"
    assert result.snapshots[0].price == Decimal("3.99")


def test_comparison_service_groups_products_and_identifies_cheapest_item(workspace_db_path) -> None:
    service = ComparisonService(AppConfig(database_path=workspace_db_path))
    products = [
        NormalizedProduct(
            store="walmart",
            product_name="Bounty Paper Towels",
            brand="Bounty",
            price=Decimal("12.49"),
            unit_price=Decimal("1.56"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
        NormalizedProduct(
            store="kroger",
            product_name="Bounty Select-A-Size Paper Towels",
            brand="Bounty",
            price=Decimal("10.99"),
            unit_price=Decimal("1.37"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
    ]

    result = service.compare(query="paper towels", zip_code="60601", products=products)

    assert result.cheapest_product is not None
    assert result.cheapest_product.store == "kroger"
    assert len(result.groups) == 1
    assert result.groups[0].confidence == MatchConfidence.EXACT
    assert result.groups[0].price_difference == Decimal("1.50")


def test_comparison_service_collects_multiple_store_results(workspace_db_path) -> None:
    service = ComparisonService(AppConfig(database_path=workspace_db_path))

    result = service.compare(query="paper towels", zip_code="60601")

    stores = {product.store for product in result.products}
    assert {"walmart", "kroger", "menards"} <= stores
    assert result.cheapest_product is not None
    assert result.cheapest_product.store in stores
    assert result.store_failures == {}


def test_comparison_service_continues_when_one_store_fails(mocker, workspace_db_path) -> None:
    service = ComparisonService(AppConfig(database_path=workspace_db_path))
    broken_adapter = mocker.MagicMock()
    broken_adapter.get_store_name.return_value = "broken_store"
    broken_adapter.search_products.side_effect = RuntimeError("adapter failure")

    mocker.patch.object(
        service._adapter_registry,  # noqa: SLF001
        "get_enabled_adapters",
        return_value=[broken_adapter],
    )

    result = service.compare(query="paper towels", zip_code="60601")

    assert result.products == []
    assert result.store_failures["broken_store"] == "adapter failure"


def test_comparison_service_tracks_price_history_changes_and_alerts(workspace_db_path) -> None:
    service = ComparisonService(AppConfig(database_path=workspace_db_path))
    repository = service._repository  # noqa: SLF001
    baseline_products = [
        NormalizedProduct(
            store="kroger",
            product_name="Bounty Paper Towels",
            brand="Bounty",
            price=Decimal("10.99"),
            unit_price=Decimal("1.37"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
        NormalizedProduct(
            store="walmart",
            product_name="Bounty Paper Towels",
            brand="Bounty",
            price=Decimal("12.49"),
            unit_price=Decimal("1.56"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
    ]
    updated_products = [
        NormalizedProduct(
            store="kroger",
            product_name="Bounty Paper Towels",
            brand="Bounty",
            price=Decimal("8.99"),
            unit_price=Decimal("1.12"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
        NormalizedProduct(
            store="walmart",
            product_name="Bounty Paper Towels",
            brand="Bounty",
            price=Decimal("11.99"),
            unit_price=Decimal("1.50"),
            quantity_size="8 rolls",
            upc="12345",
            availability="in_stock",
            location="60601",
        ),
    ]

    service.compare(query="paper towels", zip_code="60601", products=baseline_products)
    repository.save_watchlist_query("paper towels", "60601", Decimal("9.50"))

    result = service.compare(query="paper towels", zip_code="60601", products=updated_products)

    assert result.history_summary is not None
    assert result.history_summary.historical_lowest_price == Decimal("8.99")
    assert result.history_summary.historical_lowest_store == "kroger"
    assert result.history_summary.last_known_prices_by_store == {
        "kroger": Decimal("8.99"),
        "walmart": Decimal("11.99"),
    }
    assert any(
        change.store == "kroger"
        and change.previous_price == Decimal("10.99")
        and change.current_price == Decimal("8.99")
        and change.change_amount == Decimal("-2.00")
        for change in result.price_changes
    )
    assert any(
        alert.store == "kroger"
        and alert.current_price == Decimal("8.99")
        and alert.threshold_price == Decimal("9.50")
        for alert in result.alerts
    )
