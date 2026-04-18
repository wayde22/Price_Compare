from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.product import MatchConfidence, NormalizedProduct, PriceSnapshot
from app.models.search import ProductQuery


class ProductMatch(BaseModel):
    products: list[NormalizedProduct] = Field(default_factory=list)
    confidence: MatchConfidence
    score: float = Field(ge=0.0, le=100.0)
    match_basis: str


class ComparisonGroup(BaseModel):
    group_key: str
    matched_products: list[NormalizedProduct] = Field(default_factory=list)
    confidence: MatchConfidence
    cheapest_product: NormalizedProduct | None = None
    price_difference: Decimal | None = None


class PriceAlert(BaseModel):
    product_name: str
    store: str
    current_price: Decimal
    threshold_price: Decimal


class PriceChange(BaseModel):
    product_name: str
    store: str
    previous_price: Decimal | None = None
    current_price: Decimal | None = None
    change_amount: Decimal | None = None


class PriceHistorySummary(BaseModel):
    product_name: str
    historical_lowest_price: Decimal | None = None
    historical_lowest_store: str | None = None
    last_known_prices_by_store: dict[str, Decimal | None] = Field(default_factory=dict)


class PriceComparisonResult(BaseModel):
    query: ProductQuery
    products: list[NormalizedProduct] = Field(default_factory=list)
    snapshots: list[PriceSnapshot] = Field(default_factory=list)
    groups: list[ComparisonGroup] = Field(default_factory=list)
    cheapest_product: NormalizedProduct | None = None
    store_failures: dict[str, str] = Field(default_factory=dict)
    price_changes: list[PriceChange] = Field(default_factory=list)
    alerts: list[PriceAlert] = Field(default_factory=list)
    history_summary: PriceHistorySummary | None = None
