from __future__ import annotations

from abc import ABC, abstractmethod

from app.models import NormalizedProduct, ProductQuery, StoreResult


class BaseStoreAdapter(ABC):
    """Reusable base contract for store integrations."""

    @abstractmethod
    def search_products(self, query: ProductQuery, location: str | None) -> list[StoreResult]:
        raise NotImplementedError

    @abstractmethod
    def normalize_result(self, raw_result: StoreResult) -> NormalizedProduct:
        raise NotImplementedError

    @abstractmethod
    def get_store_name(self) -> str:
        raise NotImplementedError
