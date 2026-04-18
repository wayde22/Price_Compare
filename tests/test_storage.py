from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
import sqlite3

from app.models import NormalizedProduct
from app.storage.database import _run_migrations, initialize_database
from app.storage.repository import PriceRepository


def test_database_initializes_automatically(workspace_db_path) -> None:
    database_path = Path(workspace_db_path)

    connection = initialize_database(str(database_path))
    connection.close()

    assert database_path.exists()


def test_repository_persists_and_retrieves_saved_results(workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)
    timestamp = datetime.now(UTC)
    products = [
        NormalizedProduct(
            store="walmart",
            product_name="Paper Towels",
            brand="Bounty",
            price=Decimal("12.49"),
            unit_price=Decimal("1.56"),
            quantity_size="8 rolls",
            location="60601",
            timestamp=timestamp,
        ),
        NormalizedProduct(
            store="kroger",
            product_name="Paper Towels",
            brand="Bounty",
            price=Decimal("10.99"),
            unit_price=Decimal("1.37"),
            quantity_size="8 rolls",
            location="60601",
            timestamp=timestamp,
        ),
    ]

    search_id = repository.save_search("paper towels", "60601")
    comparison_run_id = repository.save_comparison_run(search_id, products[1])
    repository.save_product_results(search_id, products, comparison_run_id)

    history = repository.get_historical_prices("Paper Towels")
    lowest = repository.get_lowest_price("Paper Towels")

    assert len(history) == 2
    assert lowest is not None
    assert lowest["store"] == "kroger"
    assert lowest["price"] == "10.99"


def test_repository_saves_and_lists_watchlist_queries(workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)

    repository.save_watchlist_query("paper towels", "60601", Decimal("9.99"))
    repository.save_watchlist_query("paper towels", "60601")
    repository.save_watchlist_query("drill", "60601")

    watchlist = repository.get_watchlist_queries()

    assert len(watchlist) == 2
    assert any(entry["query"] == "paper towels" for entry in watchlist)
    assert any(entry["query"] == "drill" for entry in watchlist)
    assert any(entry["query"] == "paper towels" and entry["target_price"] is None for entry in watchlist)


def test_repository_returns_previous_and_last_known_prices(workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)
    initial_timestamp = datetime(2026, 4, 17, 12, 0, tzinfo=UTC)
    later_timestamp = datetime(2026, 4, 17, 13, 0, tzinfo=UTC)

    first_product = NormalizedProduct(
        store="kroger",
        product_name="Paper Towels",
        brand="Bounty",
        price=Decimal("10.99"),
        unit_price=Decimal("1.37"),
        quantity_size="8 rolls",
        location="60601",
        timestamp=initial_timestamp,
    )
    second_product = NormalizedProduct(
        store="kroger",
        product_name="Paper Towels",
        brand="Bounty",
        price=Decimal("9.99"),
        unit_price=Decimal("1.25"),
        quantity_size="8 rolls",
        location="60601",
        timestamp=later_timestamp,
    )

    first_search_id = repository.save_search("paper towels", "60601")
    first_run_id = repository.save_comparison_run(first_search_id, first_product)
    repository.save_product_results(first_search_id, [first_product], first_run_id)

    second_search_id = repository.save_search("paper towels", "60601")
    second_run_id = repository.save_comparison_run(second_search_id, second_product)
    repository.save_product_results(second_search_id, [second_product], second_run_id)

    previous = repository.get_previous_price_for_store("Paper Towels", "kroger")
    last_known = repository.get_last_known_prices_by_store("Paper Towels")

    assert previous is not None
    assert previous["price"] == "9.99"
    assert last_known == {"kroger": "9.99"}


def test_database_migrates_existing_watchlist_table_without_target_price() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE watchlist_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            location TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(query, location)
        )
        """
    )
    connection.commit()
    columns = {
        str(row["name"])
        for row in connection.execute("PRAGMA table_info(watchlist_queries)")
    }
    assert "target_price" not in columns

    _run_migrations(connection)

    migrated_columns = {
        str(row["name"])
        for row in connection.execute("PRAGMA table_info(watchlist_queries)")
    }
    connection.close()

    assert "target_price" in migrated_columns
