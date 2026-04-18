"""Store adapter package."""

from app.adapters.base import BaseStoreAdapter
from app.adapters.home_depot import HomeDepotAdapter
from app.adapters.kroger import KrogerAdapter
from app.adapters.menards import MenardsAdapter
from app.adapters.registry import AdapterRegistry
from app.adapters.walmart import WalmartAdapter

__all__ = [
    "AdapterRegistry",
    "BaseStoreAdapter",
    "HomeDepotAdapter",
    "KrogerAdapter",
    "MenardsAdapter",
    "WalmartAdapter",
]
