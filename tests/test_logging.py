import logging

from app.adapters.registry import AdapterRegistry
from app.core.config import AppConfig
from app.core.logging import configure_logging
from app.models import ProductQuery


def test_configure_logging_respects_debug_level() -> None:
    configure_logging(AppConfig(log_level="DEBUG"))
    logger = logging.getLogger("app.test")

    assert logging.getLogger().getEffectiveLevel() == logging.DEBUG
    assert logger.isEnabledFor(logging.DEBUG)


def test_adapter_registry_emits_adapter_specific_debug_logs(mocker, caplog, workspace_db_path) -> None:
    registry = AdapterRegistry(AppConfig(database_path=workspace_db_path, log_level="DEBUG"))
    mock_adapter = mocker.MagicMock()
    mock_adapter.get_store_name.return_value = "mock_store"
    mock_adapter.search_products.return_value = []

    mocker.patch.object(registry, "get_enabled_adapters", return_value=[mock_adapter])

    with caplog.at_level(logging.DEBUG):
        products, failures = registry.collect_products(ProductQuery(query="paper towels", location="60601"))

    assert products == []
    assert failures == {}
    assert "Running adapter for store mock_store" in caplog.text
    assert "Adapter mock_store returned 0 raw results" in caplog.text
