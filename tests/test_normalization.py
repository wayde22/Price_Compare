from pathlib import Path

from app.core.config import load_config
from app.models import NormalizedProduct, PriceSnapshot, ProductQuery, StoreResult


def test_load_config_from_toml_file() -> None:
    config_path = Path(__file__).resolve().parents[1] / "config" / "settings.toml.example"

    config = load_config(config_path)

    assert config.retry_count == 3
    assert "walmart" in config.enabled_stores
    assert config.default_zip_code == "60601"
    assert config.user_agent == "price-compare/0.1.0"


def test_load_config_applies_environment_overrides(monkeypatch) -> None:
    monkeypatch.setenv("USE_LIVE_KROGER_API", "true")
    monkeypatch.setenv("KROGER_CLIENT_ID", "client-id")
    monkeypatch.setenv("KROGER_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("USE_LIVE_WALMART_API", "true")
    monkeypatch.setenv("WALMART_CLIENT_ID", "wm-client-id")
    monkeypatch.setenv("WALMART_CLIENT_SECRET", "wm-client-secret")

    config = load_config(Path(__file__).resolve().parents[1] / "config" / "settings.toml.example")

    assert config.use_live_kroger_api is True
    assert config.kroger_client_id == "client-id"
    assert config.kroger_client_secret == "client-secret"
    assert config.use_live_walmart_api is True
    assert config.walmart_client_id == "wm-client-id"
    assert config.walmart_client_secret == "wm-client-secret"


def test_domain_models_validate_expected_fields() -> None:
    product_query = ProductQuery(query="paper towels", location="60601")
    store_result = StoreResult(store="kroger", raw_result={"name": "Paper Towels"}, location="60601")
    normalized = NormalizedProduct(
        store="kroger",
        product_name="Paper Towels",
        brand="Kroger",
        quantity_size="8 rolls",
        availability="in_stock",
        location="60601",
    )
    snapshot = PriceSnapshot(
        store="kroger",
        product_name="Paper Towels",
        location="60601",
    )

    assert product_query.query == "paper towels"
    assert store_result.raw_result["name"] == "Paper Towels"
    assert normalized.brand == "Kroger"
    assert snapshot.store == "kroger"
