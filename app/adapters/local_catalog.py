from __future__ import annotations

import json
import logging
from pathlib import Path


LOGGER = logging.getLogger(__name__)


class LocalCatalogAdapterSupport:
    def __init__(self, data_path: Path) -> None:
        self._data_path = data_path

    def load_catalog(self) -> list[dict[str, object]]:
        LOGGER.debug("Loading catalog from %s", self._data_path)
        try:
            with self._data_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            LOGGER.warning("Catalog file not found: %s", self._data_path)
            return []
        except json.JSONDecodeError:
            LOGGER.exception("Catalog file is malformed JSON: %s", self._data_path)
            return []

        if not isinstance(payload, list):
            LOGGER.warning("Catalog payload must be a list: %s", self._data_path)
            return []

        records = [item for item in payload if isinstance(item, dict)]
        LOGGER.debug("Loaded %s valid catalog records from %s", len(records), self._data_path)
        return records

    def filter_catalog(
        self,
        payload: list[dict[str, object]],
        *,
        query: str,
        location: str | None,
        fields: list[str],
    ) -> list[dict[str, object]]:
        normalized_query = query.strip().lower()
        results: list[dict[str, object]] = []
        LOGGER.debug(
            "Filtering catalog with query=%r location=%r across fields=%s",
            query,
            location,
            ",".join(fields),
        )

        for item in payload:
            searchable_text = " ".join(
                str(item.get(field, "")).strip()
                for field in fields
                if str(item.get(field, "")).strip()
            ).lower()

            if normalized_query and normalized_query not in searchable_text:
                continue

            if location and not self._matches_location(item, location):
                continue

            results.append(item)

        LOGGER.debug("Filter produced %s matching catalog records", len(results))
        return results

    def optional_text(self, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    def _matches_location(self, item: dict[str, object], location: str) -> bool:
        available_locations = item.get("locations")
        if not isinstance(available_locations, list):
            return True
        return location in [str(entry) for entry in available_locations]
