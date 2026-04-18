from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from decimal import Decimal, InvalidOperation

from app.adapters.kroger import KrogerAdapter
from app.adapters.walmart import WalmartAdapter
from app.core.config import AppConfig, load_config
from app.core.exceptions import AppError
from app.core.logging import configure_logging
from app.models import ComparisonGroup, NormalizedProduct, PriceComparisonResult, ProductQuery
from app.services.comparison_service import ComparisonService
from app.storage.database import initialize_database
from app.storage.repository import PriceRepository

LOGGER = logging.getLogger(__name__)


def main() -> int:
    config = load_config()
    configure_logging(config)
    LOGGER.info("Application started")
    initialize_database(config.database_path).close()
    LOGGER.info("Database initialized at %s", config.database_path)

    try:
        run_cli(config)
    except KeyboardInterrupt:
        LOGGER.error("Application interrupted by user")
        print("\nCancelled.")
        return 1
    except Exception as exc:
        LOGGER.exception("Unhandled application error: %s", exc)
        print("An unexpected error occurred.")
        return 1

    return 0


def run_cli(config: AppConfig) -> None:
    repository = PriceRepository(config.database_path)
    action = input(
        "Choose action [search/watchlist/history/schedule/kroger-check/walmart-check] (default search): "
    ).strip().lower() or "search"
    if action == "watchlist":
        _run_watchlist_mode(config, repository)
        return
    if action == "history":
        _run_history_mode(repository)
        return
    if action == "schedule":
        _run_schedule_mode(config, repository)
        return
    if action == "kroger-check":
        _run_kroger_check_mode(config)
        return
    if action == "walmart-check":
        _run_walmart_check_mode(config)
        return

    query = input("Enter product search query: ").strip()
    zip_code = input(f"Enter ZIP code [{config.default_zip_code or 'optional'}]: ").strip()

    if not zip_code:
        zip_code = config.default_zip_code

    LOGGER.info("User provided query=%r zip_code=%r", query, zip_code)

    service = ComparisonService(config)
    result = service.compare(query=query, zip_code=zip_code)
    lowest_price = None
    if result.cheapest_product is not None:
        lowest_price = repository.get_lowest_price(result.cheapest_product.product_name)

    _print_result(result, config, lowest_price)
    _handle_export(result)
    _handle_watchlist_save(repository, result.query.query, result.query.location)


def _run_watchlist_mode(config: AppConfig, repository: PriceRepository) -> None:
    entries = repository.get_watchlist_queries()
    if not entries:
        print("\nNo watchlist queries saved.")
        return

    print("\nWatchlist")
    print("---------")
    for index, entry in enumerate(entries, start=1):
        location = entry["location"] or "not provided"
        print(f"{index}. {entry['query']} ({location})")

    rerun_all = input("Re-run all watchlist queries now? [y/N]: ").strip().lower()
    if rerun_all != "y":
        return

    _run_scheduled_queries(config, repository, entries)


def _run_history_mode(repository: PriceRepository) -> None:
    query = input("Enter product name for history: ").strip()
    if not query:
        print("\nNo product name provided.")
        return

    history = repository.get_historical_prices(query)
    lowest = repository.get_lowest_price(query)
    last_known = repository.get_last_known_prices_by_store(query)

    print("\nPrice history")
    print("-------------")
    if lowest is not None:
        print(f"Historical lowest: {lowest['store']} | {lowest['product_name']} | ${lowest['price']}")
    else:
        print("Historical lowest: unavailable")

    if last_known:
        print("Last known prices by store:")
        for store, price in last_known.items():
            print(f"  - {store}: ${price}" if price is not None else f"  - {store}: n/a")
    else:
        print("Last known prices by store: unavailable")

    if history:
        print("Recorded price history:")
        for row in history:
            print(
                f"  - {row['recorded_at']} | {row['store']} | "
                f"${row['price'] if row['price'] is not None else 'n/a'} | {row['product_name']}"
            )
    else:
        print("Recorded price history: unavailable")


def _run_schedule_mode(config: AppConfig, repository: PriceRepository) -> None:
    entries = repository.get_watchlist_queries()
    if not entries:
        print("\nNo watchlist queries saved.")
        return

    print("\nScheduled run starting...")
    _run_scheduled_queries(config, repository, entries)


def _run_kroger_check_mode(config: AppConfig) -> None:
    print("\nKroger live connectivity check")
    print("-----------------------------")
    _print_kroger_check_config(config)

    if not config.use_live_kroger_api:
        print("Live Kroger API mode is disabled in config.")
        print("Set use_live_kroger_api = true and provide Kroger credentials first.")
        return

    query = input("Enter Kroger test query [milk]: ").strip() or "milk"
    zip_code = input(f"Enter ZIP code [{config.default_zip_code or 'optional'}]: ").strip()
    if not zip_code:
        zip_code = config.default_zip_code

    LOGGER.info("Running Kroger connectivity check query=%r zip_code=%r", query, zip_code)
    adapter = KrogerAdapter(config=config)
    product_query = ProductQuery(query=query, location=zip_code)

    try:
        raw_results = adapter.search_products(product_query, zip_code)
        normalized_results = [adapter.normalize_result(result) for result in raw_results[:5]]
    except AppError as exc:
        print(f"Connection check failed: {exc}")
        return
    except Exception as exc:
        LOGGER.exception("Unexpected Kroger connectivity check failure: %s", exc)
        print(f"Connection check failed: {exc}")
        return

    print(f"Connection successful. Retrieved {len(raw_results)} raw result(s).")
    if not normalized_results:
        print("No normalized products were returned for that query and ZIP code.")
        return

    print("Sample normalized results:")
    _print_table(normalized_results, normalized_results[0])


def _run_walmart_check_mode(config: AppConfig) -> None:
    print("\nWalmart live connectivity check")
    print("------------------------------")
    _print_walmart_check_config(config)

    if not config.use_live_walmart_api:
        print("Live Walmart API mode is disabled in config.")
        print("Set use_live_walmart_api = true and provide Walmart credentials first.")
        return

    query = input("Enter Walmart test query [milk]: ").strip() or "milk"
    zip_code = input(f"Enter ZIP code [{config.default_zip_code or 'optional'}]: ").strip()
    if not zip_code:
        zip_code = config.default_zip_code

    LOGGER.info("Running Walmart connectivity check query=%r zip_code=%r", query, zip_code)
    adapter = WalmartAdapter(config=config)
    product_query = ProductQuery(query=query, location=zip_code)

    try:
        raw_results = adapter.search_products(product_query, zip_code)
        normalized_results = [adapter.normalize_result(result) for result in raw_results[:5]]
    except AppError as exc:
        print(f"Connection check failed: {exc}")
        return
    except Exception as exc:
        LOGGER.exception("Unexpected Walmart connectivity check failure: %s", exc)
        print(f"Connection check failed: {exc}")
        return

    print(f"Connection successful. Retrieved {len(raw_results)} raw result(s).")
    if not normalized_results:
        print("No normalized products were returned for that query and ZIP code.")
        return

    print("Sample normalized results:")
    _print_table(normalized_results, normalized_results[0])


def _print_kroger_check_config(config: AppConfig) -> None:
    print("Config summary:")
    print(f"  - live API enabled: {_bool_label(config.use_live_kroger_api)}")
    print(f"  - API base URL: {config.kroger_api_base_url}")
    print(f"  - scope: {config.kroger_scope}")
    print(f"  - search limit: {config.kroger_search_limit}")
    print(f"  - client ID configured: {_bool_label(bool(config.kroger_client_id))}")
    print(f"  - client secret configured: {_bool_label(bool(config.kroger_client_secret))}")
    print(f"  - default ZIP code: {config.default_zip_code or 'not set'}")


def _print_walmart_check_config(config: AppConfig) -> None:
    print("Config summary:")
    print(f"  - live API enabled: {_bool_label(config.use_live_walmart_api)}")
    print(f"  - API base URL: {config.walmart_api_base_url}")
    print(f"  - search limit: {config.walmart_search_limit}")
    print(f"  - client ID configured: {_bool_label(bool(config.walmart_client_id))}")
    print(f"  - client secret configured: {_bool_label(bool(config.walmart_client_secret))}")
    print(f"  - default ZIP code: {config.default_zip_code or 'not set'}")


def _bool_label(value: bool) -> str:
    return "yes" if value else "no"


def _run_scheduled_queries(
    config: AppConfig,
    repository: PriceRepository,
    entries: list[dict[str, str | None]],
) -> None:
    service = ComparisonService(config)
    for entry in entries:
        result = service.compare(query=str(entry["query"]), zip_code=entry["location"])
        lowest_price = None
        if result.cheapest_product is not None:
            lowest_price = repository.get_lowest_price(result.cheapest_product.product_name)
        _print_result(result, config, lowest_price)


def _print_result(
    result: PriceComparisonResult,
    config: AppConfig,
    lowest_price: dict[str, str | None] | None,
) -> None:
    print()
    print("Price comparison results")
    print("------------------------")
    print(f"Query: {result.query.query}")
    print(f"ZIP code: {result.query.location or 'not provided'}")
    print(f"Stores enabled: {', '.join(config.enabled_stores)}")

    if result.groups:
        for index, group in enumerate(result.groups, start=1):
            _print_group(index, group)
    elif result.products:
        print("\nResults:")
        _print_table(result.products, result.cheapest_product)
    else:
        print("\nNo products found.")

    if result.cheapest_product is not None and result.cheapest_product.price is not None:
        print(
            f"\nCheapest item: {result.cheapest_product.store} | "
            f"{result.cheapest_product.product_name} | ${result.cheapest_product.price}"
        )
    else:
        print("\nCheapest item: unavailable")

    if lowest_price is not None:
        print(
            "Lowest saved price: "
            f"{lowest_price['store']} | {lowest_price['product_name']} | ${lowest_price['price']}"
        )

    if result.history_summary is not None:
        print("Last known prices by store:")
        if result.history_summary.last_known_prices_by_store:
            for store, price in result.history_summary.last_known_prices_by_store.items():
                print(f"  - {store}: ${price}" if price is not None else f"  - {store}: n/a")
        else:
            print("  - unavailable")

    if result.price_changes:
        print("Price changes since last run:")
        for change in result.price_changes:
            previous = f"${change.previous_price}" if change.previous_price is not None else "n/a"
            current = f"${change.current_price}" if change.current_price is not None else "n/a"
            delta = f"${change.change_amount}" if change.change_amount is not None else "n/a"
            print(f"  - {change.store}: {previous} -> {current} (change {delta})")

    if result.alerts:
        print("Alerts:")
        for alert in result.alerts:
            print(
                f"  - {alert.store} | {alert.product_name} is ${alert.current_price}, "
                f"below threshold ${alert.threshold_price}"
            )

    if result.store_failures:
        print("\nStore failures:")
        for store_name, message in result.store_failures.items():
            print(f"  - {store_name}: {message}")


def _print_group(index: int, group: ComparisonGroup) -> None:
    print(f"\nGroup {index}: {group.group_key}")
    print(f"Confidence: {group.confidence.value}")
    if group.price_difference is not None:
        print(f"Price difference: ${group.price_difference}")
    _print_table(group.matched_products, group.cheapest_product)


def _print_table(products: list[NormalizedProduct], cheapest_product: NormalizedProduct | None) -> None:
    headers = ["store", "product name", "price", "unit price", "confidence", "cheapest"]
    rows = []
    for product in products:
        rows.append(
            [
                product.store,
                product.product_name,
                _format_money(product.price),
                _format_money(product.unit_price),
                product.match_confidence.value if product.match_confidence is not None else "n/a",
                "YES" if cheapest_product is not None and _is_same_product(product, cheapest_product) else "",
            ]
        )

    widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))

    print(_format_row(headers, widths))
    print(_format_separator(widths))
    for row in rows:
        print(_format_row(row, widths))


def _format_row(values: list[str], widths: list[int]) -> str:
    return " | ".join(value.ljust(widths[index]) for index, value in enumerate(values))


def _format_separator(widths: list[int]) -> str:
    return "-+-".join("-" * width for width in widths)


def _format_money(value) -> str:
    return f"${value}" if value is not None else "n/a"


def _is_same_product(left: NormalizedProduct, right: NormalizedProduct) -> bool:
    return (
        left.store == right.store
        and left.product_name == right.product_name
        and left.price == right.price
        and left.location == right.location
    )


def _handle_export(result: PriceComparisonResult) -> None:
    export_choice = input("Export results? [none/json/csv/both]: ").strip().lower() or "none"
    if export_choice == "none":
        return

    export_dir = Path("exports")
    export_dir.mkdir(parents=True, exist_ok=True)
    safe_name = result.query.query.lower().replace(" ", "_")
    base_path = export_dir / f"{safe_name}_{result.query.location or 'default'}"

    if export_choice in {"json", "both"}:
        json_path = base_path.with_suffix(".json")
        with json_path.open("w", encoding="utf-8") as handle:
            json.dump(result.model_dump(mode="json"), handle, indent=2)
        print(f"Exported JSON: {json_path}")

    if export_choice in {"csv", "both"}:
        csv_path = base_path.with_suffix(".csv")
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["group", "store", "product_name", "price", "unit_price", "confidence", "cheapest"],
            )
            writer.writeheader()
            for group in result.groups:
                for product in group.matched_products:
                    writer.writerow(
                        {
                            "group": group.group_key,
                            "store": product.store,
                            "product_name": product.product_name,
                            "price": product.price,
                            "unit_price": product.unit_price,
                            "confidence": product.match_confidence.value if product.match_confidence else group.confidence.value,
                            "cheapest": _is_same_product(product, group.cheapest_product) if group.cheapest_product else False,
                        }
                    )
        print(f"Exported CSV: {csv_path}")


def _handle_watchlist_save(repository: PriceRepository, query: str, location: str | None) -> None:
    save_choice = input("Save this query to watchlist? [y/N]: ").strip().lower()
    if save_choice == "y":
        threshold_input = input("Optional alert threshold price (press Enter to skip): ").strip()
        parsed_threshold = None
        if threshold_input:
            try:
                parsed_threshold = Decimal(threshold_input)
            except InvalidOperation:
                print("Invalid threshold price, skipping alert threshold.")
        repository.save_watchlist_query(query, location, parsed_threshold)
        print("Saved to watchlist.")
