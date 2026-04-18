from datetime import UTC, datetime
from decimal import Decimal

from app.models import MatchConfidence, NormalizedProduct
from app.services.matching_service import MatchingService
from app.utils.matching import similarity


def test_similarity_returns_higher_score_for_closer_strings() -> None:
    close_score = similarity("organic milk", "organic whole milk")
    far_score = similarity("organic milk", "cordless drill")

    assert close_score > far_score


def _product(
    *,
    store: str,
    product_name: str,
    brand: str | None = None,
    price: str = "1.00",
    quantity_size: str | None = None,
    upc: str | None = None,
    sku_model_number: str | None = None,
) -> NormalizedProduct:
    return NormalizedProduct(
        store=store,
        product_name=product_name,
        brand=brand,
        price=Decimal(price),
        quantity_size=quantity_size,
        upc=upc,
        sku_model_number=sku_model_number,
        location="60601",
        timestamp=datetime.now(UTC),
    )


def test_matching_service_prioritizes_upc_and_assigns_exact_confidence() -> None:
    service = MatchingService()
    products = [
        _product(store="walmart", product_name="Bounty Paper Towels", upc="12345", quantity_size="8 rolls"),
        _product(store="kroger", product_name="Bounty Select-A-Size Paper Towels", upc="12345", quantity_size="8 rolls"),
    ]

    matches = service.match_products(products)

    assert len(matches) == 1
    assert matches[0].confidence == MatchConfidence.EXACT
    assert matches[0].match_basis == "upc"


def test_matching_service_rejects_mismatched_sizes_and_unrelated_variants() -> None:
    service = MatchingService()
    products = [
        _product(store="walmart", product_name="Coke Zero", brand="Coca-Cola", quantity_size="12 oz"),
        _product(store="kroger", product_name="Coke Zero", brand="Coca-Cola", quantity_size="2 liter"),
        _product(store="menards", product_name="Sprite Lemon Lime", brand="Sprite", quantity_size="12 oz"),
    ]

    matches = service.match_products(products)

    assert len(matches) == 3


def test_matching_service_assigns_possible_confidence_for_fuzzy_title_matches() -> None:
    service = MatchingService()
    products = [
        _product(store="walmart", product_name="DeWalt 20V Cordless Drill Driver", brand="DeWalt", quantity_size="1 kit"),
        _product(store="home_depot", product_name="DeWalt 20V Max Drill Kit", brand="DeWalt", quantity_size="1 kit"),
    ]

    matches = service.match_products(products)

    assert len(matches) == 1
    assert matches[0].confidence in {MatchConfidence.STRONG, MatchConfidence.POSSIBLE}
