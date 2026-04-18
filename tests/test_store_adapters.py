from pathlib import Path

import pytest

from app.adapters.home_depot import HomeDepotAdapter
from app.adapters.local_catalog import LocalCatalogAdapterSupport
from app.adapters.menards import MenardsAdapter
from app.adapters.walmart import WalmartAdapter
from app.core.exceptions import ParseError
from app.core.config import AppConfig
from app.models import ProductQuery


def test_walmart_adapter_search_and_normalize_successfully() -> None:
    adapter = WalmartAdapter()

    results = adapter.search_products(ProductQuery(query="paper towels", location="60601"), "60601")

    assert results
    normalized = adapter.normalize_result(results[0])
    assert normalized.store == "walmart"
    assert normalized.product_name == "Bounty Select-A-Size Paper Towels"
    assert str(normalized.price) == "12.49"


class WalmartStubHttpClient:
    def __init__(self) -> None:
        self.post_calls: list[dict[str, object]] = []
        self.get_calls: list[dict[str, object]] = []

    def post_form(self, url: str, *, headers=None, data=None):
        self.post_calls.append({"url": url, "headers": headers, "data": data})
        return WalmartStubResponse({"access_token": "wm-token"})

    def get(self, url: str, headers=None, params=None):
        self.get_calls.append({"url": url, "headers": headers, "params": params})
        return WalmartStubResponse(
            {
                "items": [
                    {
                        "itemId": "123456789",
                        "productName": "Great Value Whole Milk",
                        "brand": "Great Value",
                        "price": "3.78",
                        "upc": "078742100001",
                        "availabilityStatus": "IN_STOCK",
                        "productPageUrl": "https://www.walmart.com/ip/great-value-whole-milk/123456789",
                        "size": "128 fl oz",
                    }
                ]
            }
        )


class WalmartStubResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def json(self) -> dict[str, object]:
        return self._payload


def test_walmart_adapter_uses_live_api_when_enabled() -> None:
    http_client = WalmartStubHttpClient()
    adapter = WalmartAdapter(
        config=AppConfig(
            use_live_walmart_api=True,
            walmart_client_id="client-id",
            walmart_client_secret="client-secret",
        ),
        http_client=http_client,
    )

    results = adapter.search_products(ProductQuery(query="milk", location="62959"), "62959")

    assert len(results) == 1
    assert http_client.post_calls
    assert http_client.get_calls[0]["params"] == {
        "query": "milk",
        "limit": "10",
    }
    normalized = adapter.normalize_result(results[0])
    assert normalized.product_name == "Great Value Whole Milk"
    assert str(normalized.price) == "3.78"
    assert normalized.availability == "IN_STOCK"


def test_walmart_adapter_falls_back_to_local_catalog_when_live_enabled_without_credentials(caplog) -> None:
    adapter = WalmartAdapter(config=AppConfig(use_live_walmart_api=True))

    with caplog.at_level("WARNING"):
        results = adapter.search_products(ProductQuery(query="paper towels", location="60601"), "60601")

    assert results
    assert "credentials are not configured" in caplog.text


def test_home_depot_adapter_uses_model_number_when_present() -> None:
    adapter = HomeDepotAdapter()

    results = adapter.search_products(ProductQuery(query="drill", location="60601"), "60601")

    assert results
    normalized = adapter.normalize_result(results[0])
    assert normalized.store == "home_depot"
    assert normalized.sku_model_number is not None


def test_menards_adapter_prefers_rebate_price_over_sale_and_base(workspace_temp_dir: Path) -> None:
    data_path = workspace_temp_dir / "menards_products.json"
    data_path.write_text(
        """
        [
          {
            "product_name": "Utility Knife",
            "brand": "Menards",
            "base_price": "$8.99",
            "sale_price": "$7.49",
            "rebate_price": "$5.99",
            "availability": "in_stock",
            "locations": ["60601"]
          }
        ]
        """.strip(),
        encoding="utf-8",
    )
    adapter = MenardsAdapter(data_path=data_path)

    results = adapter.search_products(ProductQuery(query="knife", location="60601"), "60601")

    assert results
    normalized = adapter.normalize_result(results[0])
    assert str(normalized.price) == "5.99"


def test_local_catalog_support_returns_empty_list_for_non_list_payload(workspace_temp_dir: Path, caplog) -> None:
    data_path = workspace_temp_dir / "not_a_list.json"
    data_path.write_text('{"product_name": "Paper Towels"}', encoding="utf-8")
    support = LocalCatalogAdapterSupport(data_path)

    with caplog.at_level("WARNING"):
        payload = support.load_catalog()

    assert payload == []
    assert "Catalog payload must be a list" in caplog.text


def test_local_catalog_support_filters_by_location() -> None:
    support = LocalCatalogAdapterSupport(Path("unused.json"))
    payload = [
        {"product_name": "Paper Towels", "locations": ["60601"]},
        {"product_name": "Paper Towels", "locations": ["99999"]},
    ]

    results = support.filter_catalog(payload, query="paper", location="60601", fields=["product_name"])

    assert len(results) == 1
    assert results[0]["locations"] == ["60601"]


@pytest.mark.parametrize(
    ("adapter_class", "store_name"),
    [
        (WalmartAdapter, "Walmart"),
        (HomeDepotAdapter, "Home Depot"),
        (MenardsAdapter, "Menards"),
    ],
)
def test_adapters_raise_for_missing_product_name(adapter_class, store_name: str, workspace_temp_dir: Path) -> None:
    data_path = workspace_temp_dir / f"{store_name.lower().replace(' ', '_')}_missing_name.json"
    data_path.write_text(
        """
        [
          {"brand": "Store Brand", "price": "$4.99", "locations": ["60601"]}
        ]
        """.strip(),
        encoding="utf-8",
    )
    adapter = adapter_class(data_path=data_path)
    results = adapter.search_products(ProductQuery(query="store", location="60601"), "60601")

    assert len(results) == 1
    with pytest.raises(ParseError, match="product_name"):
        adapter.normalize_result(results[0])
