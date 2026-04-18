from __future__ import annotations


class SearchService:
    """Placeholder service for future store search orchestration."""

    def search(self, query: str, zip_code: str | None) -> list[dict[str, object]]:
        return [{"query": query, "zip_code": zip_code}]
