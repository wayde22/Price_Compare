from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.models import NormalizedProduct
from app.storage.database import initialize_database


class PriceRepository:
    def __init__(self, database_path: str) -> None:
        self._database_path = database_path
        initialize_database(database_path).close()

    def save_search(self, query: str, location: str | None) -> int:
        with initialize_database(self._database_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO searches (query, location, created_at)
                VALUES (?, ?, ?)
                """,
                (query, location, self._now()),
            )
            connection.commit()
            return int(cursor.lastrowid)

    def save_product_results(
        self,
        search_id: int,
        products: list[NormalizedProduct],
        comparison_run_id: int | None = None,
    ) -> list[int]:
        product_ids: list[int] = []
        with initialize_database(self._database_path) as connection:
            for product in products:
                product_id = self._insert_product(connection, product)
                product_ids.append(product_id)
                connection.execute(
                    """
                    INSERT INTO price_snapshots (
                        product_id, search_id, comparison_run_id, price, unit_price, recorded_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        product_id,
                        search_id,
                        comparison_run_id,
                        self._decimal_to_text(product.price),
                        self._decimal_to_text(product.unit_price),
                        product.timestamp.isoformat(),
                        self._now(),
                    ),
                )
            connection.commit()
        return product_ids

    def save_comparison_run(self, search_id: int, cheapest_product: NormalizedProduct | None) -> int:
        with initialize_database(self._database_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO comparison_runs (
                    search_id, cheapest_store, cheapest_product_name, cheapest_price, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    search_id,
                    cheapest_product.store if cheapest_product is not None else None,
                    cheapest_product.product_name if cheapest_product is not None else None,
                    self._decimal_to_text(cheapest_product.price if cheapest_product is not None else None),
                    self._now(),
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)

    def get_historical_prices(self, product_name: str) -> list[dict[str, str | None]]:
        with initialize_database(self._database_path) as connection:
            rows = connection.execute(
                """
                SELECT p.store, p.product_name, ps.price, ps.unit_price, ps.recorded_at, p.location
                FROM price_snapshots ps
                JOIN products p ON p.id = ps.product_id
                WHERE p.product_name = ?
                ORDER BY ps.recorded_at ASC
                """,
                (product_name,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_lowest_price(self, product_name: str) -> dict[str, str | None] | None:
        with initialize_database(self._database_path) as connection:
            row = connection.execute(
                """
                SELECT p.store, p.product_name, ps.price, ps.unit_price, ps.recorded_at, p.location
                FROM price_snapshots ps
                JOIN products p ON p.id = ps.product_id
                WHERE p.product_name = ? AND ps.price IS NOT NULL
                ORDER BY CAST(ps.price AS REAL) ASC, ps.recorded_at ASC
                LIMIT 1
                """,
                (product_name,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_last_known_prices_by_store(self, product_name: str) -> dict[str, str | None]:
        with initialize_database(self._database_path) as connection:
            rows = connection.execute(
                """
                SELECT p.store, ps.price
                FROM price_snapshots ps
                JOIN products p ON p.id = ps.product_id
                JOIN (
                    SELECT p2.store AS store_name, MAX(ps2.recorded_at) AS latest_recorded_at
                    FROM price_snapshots ps2
                    JOIN products p2 ON p2.id = ps2.product_id
                    WHERE p2.product_name = ?
                    GROUP BY p2.store
                ) latest
                  ON latest.store_name = p.store
                 AND latest.latest_recorded_at = ps.recorded_at
                WHERE p.product_name = ?
                """
                ,
                (product_name, product_name),
            ).fetchall()
        return {str(row["store"]): row["price"] for row in rows}

    def get_previous_price_for_store(self, product_name: str, store: str) -> dict[str, str | None] | None:
        with initialize_database(self._database_path) as connection:
            row = connection.execute(
                """
                SELECT p.store, p.product_name, ps.price, ps.recorded_at
                FROM price_snapshots ps
                JOIN products p ON p.id = ps.product_id
                WHERE p.product_name = ? AND p.store = ? AND ps.price IS NOT NULL
                ORDER BY ps.recorded_at DESC
                LIMIT 1
                """,
                (product_name, store),
            ).fetchone()
        return dict(row) if row is not None else None

    def save_watchlist_query(self, query: str, location: str | None, target_price: Decimal | None = None) -> int:
        timestamp = self._now()
        with initialize_database(self._database_path) as connection:
            connection.execute(
                """
                INSERT INTO watchlist_queries (query, location, target_price, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(query, location)
                DO UPDATE SET target_price = excluded.target_price, updated_at = excluded.updated_at
                """,
                (query, location, self._decimal_to_text(target_price), timestamp, timestamp),
            )
            row = connection.execute(
                """
                SELECT id
                FROM watchlist_queries
                WHERE query = ? AND (location IS ? OR location = ?)
                """,
                (query, location, location),
            ).fetchone()
            connection.commit()
            return int(row["id"]) if row is not None else 0

    def get_watchlist_queries(self) -> list[dict[str, str | None]]:
        with initialize_database(self._database_path) as connection:
            rows = connection.execute(
                """
                SELECT id, query, location, target_price, created_at, updated_at
                FROM watchlist_queries
                ORDER BY updated_at DESC, id DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def _insert_product(self, connection, product: NormalizedProduct) -> int:
        cursor = connection.execute(
            """
            INSERT INTO products (
                store, product_name, brand, quantity_size, upc, sku_model_number,
                url, availability, location, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product.store,
                product.product_name,
                product.brand,
                product.quantity_size,
                product.upc,
                product.sku_model_number,
                str(product.url) if product.url is not None else None,
                product.availability,
                product.location,
                self._now(),
                self._now(),
            ),
        )
        return int(cursor.lastrowid)

    def _now(self) -> str:
        return datetime.now(UTC).isoformat()

    def _decimal_to_text(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None
