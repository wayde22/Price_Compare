from __future__ import annotations

from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    location TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    product_name TEXT NOT NULL,
    brand TEXT,
    quantity_size TEXT,
    upc TEXT,
    sku_model_number TEXT,
    url TEXT,
    availability TEXT,
    location TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comparison_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    search_id INTEGER NOT NULL,
    cheapest_store TEXT,
    cheapest_product_name TEXT,
    cheapest_price TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(search_id) REFERENCES searches(id)
);

CREATE TABLE IF NOT EXISTS watchlist_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    location TEXT,
    target_price TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(query, location)
);

CREATE TABLE IF NOT EXISTS price_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    search_id INTEGER NOT NULL,
    comparison_run_id INTEGER,
    price TEXT,
    unit_price TEXT,
    recorded_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(product_id) REFERENCES products(id),
    FOREIGN KEY(search_id) REFERENCES searches(id),
    FOREIGN KEY(comparison_run_id) REFERENCES comparison_runs(id)
);
"""

def initialize_database(database_path: str) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return _configure_connection(path)
    except sqlite3.OperationalError:
        journal_path = Path(f"{path}-journal")
        try:
            journal_path.unlink(missing_ok=True)
        except OSError:
            pass
        return _configure_connection(path)


def _configure_connection(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=MEMORY;")
    connection.execute("PRAGMA synchronous=NORMAL;")
    connection.executescript(SCHEMA)
    _run_migrations(connection)
    connection.commit()
    return connection


def _run_migrations(connection: sqlite3.Connection) -> None:
    watchlist_columns = {
        str(row["name"])
        for row in connection.execute("PRAGMA table_info(watchlist_queries)")
    }
    if "target_price" not in watchlist_columns:
        connection.execute("ALTER TABLE watchlist_queries ADD COLUMN target_price TEXT")
