from decimal import Decimal

from app.core.exceptions import ParseError
from app.core.config import AppConfig
from app.adapters.kroger import KrogerAdapter
from app.models import ProductQuery


def test_kroger_adapter_search_and_normalize_successfully() -> None:
    adapter = KrogerAdapter()

    results = adapter.search_products(ProductQuery(query="paper towels", location="60601"), "60601")

    assert results
    normalized = adapter.normalize_result(results[0])
    assert normalized.store == "kroger"
    assert normalized.product_name == "Bounty Select-A-Size Paper Towels"
    assert str(normalized.price) == "10.99"
    assert normalized.upc == "0003700051234"


def test_kroger_adapter_returns_empty_results_for_no_match() -> None:
    adapter = KrogerAdapter()

    results = adapter.search_products(ProductQuery(query="nonexistent item", location="60601"), "60601")

    assert results == []


def test_kroger_adapter_handles_malformed_data(workspace_temp_dir) -> None:
    malformed_path = workspace_temp_dir / "kroger_bad.json"
    malformed_path.write_text(
        """
        [
          {"brand": "Kroger", "price": "4.99"},
          {"product_name": "Broken Price", "price": "not-a-number"}
        ]
        """.strip(),
        encoding="utf-8",
    )

    adapter = KrogerAdapter(data_path=malformed_path)

    results = adapter.search_products(ProductQuery(query="broken", location="60601"), "60601")

    assert len(results) == 1
    normalized = adapter.normalize_result(results[0])
    assert normalized.product_name == "Broken Price"
    assert normalized.price is None


def test_kroger_adapter_returns_empty_for_invalid_json_file(workspace_temp_dir) -> None:
    broken_json_path = workspace_temp_dir / "invalid.json"
    broken_json_path.write_text("{not-json", encoding="utf-8")
    adapter = KrogerAdapter(data_path=broken_json_path)

    results = adapter.search_products(ProductQuery(query="milk", location="60601"), "60601")

    assert results == []


def test_kroger_adapter_raises_for_missing_product_name(workspace_temp_dir) -> None:
    missing_name_path = workspace_temp_dir / "missing_name.json"
    missing_name_path.write_text(
        """
        [
          {"brand": "Kroger", "price": "4.99", "locations": ["60601"]}
        ]
        """.strip(),
        encoding="utf-8",
    )
    adapter = KrogerAdapter(data_path=missing_name_path)
    results = adapter.search_products(ProductQuery(query="kroger", location="60601"), "60601")

    assert len(results) == 1
    try:
        adapter.normalize_result(results[0])
    except ParseError as exc:
        assert "product_name" in str(exc)
    else:
        raise AssertionError("Expected ParseError for missing product_name")


class StubHttpClient:
    def __init__(self) -> None:
        self.post_calls: list[dict[str, object]] = []
        self.get_calls: list[dict[str, object]] = []

    def post_form(self, url: str, *, headers=None, data=None):
        self.post_calls.append({"url": url, "headers": headers, "data": data})
        return StubResponse({"access_token": "test-token"})

    def get(self, url: str, headers=None, params=None):
        self.get_calls.append({"url": url, "headers": headers, "params": params})
        return StubResponse(
            {
                "data": [
                    {
                        "productId": "0001111041700",
                        "upc": "0001111041700",
                        "brand": "Simple Truth",
                        "description": "Simple Truth Organic Whole Milk",
                        "productPageURI": "https://www.kroger.com/p/simple-truth-organic-whole-milk/0001111041700",
                        "items": [
                            {
                                "itemId": "item-123",
                                "size": "64 fl oz",
                                "price": {
                                    "regular": 4.29,
                                    "promo": 3.99,
                                    "unit": 0.07,
                                },
                                "fulfillment": [
                                    {"availability": "in_stock"},
                                ],
                            }
                        ],
                    }
                ]
            }
        )


class StubResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def json(self) -> dict[str, object]:
        return self._payload


def test_kroger_adapter_uses_live_api_when_enabled() -> None:
    http_client = StubHttpClient()
    adapter = KrogerAdapter(
        config=AppConfig(
            use_live_kroger_api=True,
            kroger_client_id="client-id",
            kroger_client_secret="client-secret",
            kroger_scope="product.compact",
        ),
        http_client=http_client,
    )

    results = adapter.search_products(ProductQuery(query="milk", location="62959"), "62959")

    assert len(results) == 1
    assert http_client.post_calls
    assert http_client.get_calls[0]["params"] == {
        "filter.term": "milk",
        "filter.limit": "10",
        "filter.zipCode.near": "62959",
    }
    normalized = adapter.normalize_result(results[0])
    assert normalized.product_name == "Simple Truth Organic Whole Milk"
    assert normalized.price == Decimal("3.99")
    assert normalized.unit_price == Decimal("0.07")
    assert normalized.availability == "in_stock"
    assert normalized.location == "62959"


def test_kroger_adapter_falls_back_to_local_catalog_when_live_enabled_without_credentials(caplog) -> None:
    adapter = KrogerAdapter(config=AppConfig(use_live_kroger_api=True))

    with caplog.at_level("WARNING"):
        results = adapter.search_products(ProductQuery(query="paper towels", location="60601"), "60601")

    assert results
    assert "credentials are not configured" in caplog.text
