from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class MatchConfidence(StrEnum):
    EXACT = "exact"
    STRONG = "strong"
    POSSIBLE = "possible"
    WEAK = "weak"


class StoreResult(BaseModel):
    store: str
    raw_result: dict[str, Any] = Field(default_factory=dict)
    location: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class NormalizedProduct(BaseModel):
    store: str
    product_name: str
    brand: str | None = None
    price: Decimal | None = None
    unit_price: Decimal | None = None
    quantity_size: str | None = None
    upc: str | None = None
    sku_model_number: str | None = None
    url: HttpUrl | None = None
    availability: str | None = None
    location: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    match_confidence: MatchConfidence | None = None
    match_score: float | None = None


class PriceSnapshot(BaseModel):
    store: str
    product_name: str
    price: Decimal | None = None
    unit_price: Decimal | None = None
    location: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
