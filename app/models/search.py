from __future__ import annotations

from pydantic import BaseModel, Field


class ProductQuery(BaseModel):
    query: str = Field(min_length=1)
    location: str | None = None
