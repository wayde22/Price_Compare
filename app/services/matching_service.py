from __future__ import annotations

from app.models import MatchConfidence, NormalizedProduct, ProductMatch
from app.utils.matching import (
    canonicalize_text,
    normalize_identifier,
    same_size,
    similarity,
    variant_signature,
)


class MatchingService:
    def match_products(self, products: list[NormalizedProduct]) -> list[ProductMatch]:
        remaining = list(products)
        matches: list[ProductMatch] = []

        while remaining:
            anchor = remaining.pop(0)
            group = [anchor]
            best_confidence = MatchConfidence.WEAK
            best_score = 0.0
            best_basis = "single"
            matched_any = False

            unmatched: list[NormalizedProduct] = []
            for candidate in remaining:
                match = self._match_pair(anchor, candidate)
                if match is None:
                    unmatched.append(candidate)
                    continue

                matched_any = True
                group.append(
                    candidate.model_copy(
                        update={
                            "match_confidence": match.confidence,
                            "match_score": match.score,
                        }
                    )
                )
                if match.score >= best_score:
                    best_score = match.score
                    best_confidence = match.confidence
                    best_basis = match.match_basis

            remaining = unmatched
            seeded_anchor = anchor.model_copy(
                update={
                    "match_confidence": best_confidence if matched_any else MatchConfidence.WEAK,
                    "match_score": best_score if matched_any else 0.0,
                }
            )
            group[0] = seeded_anchor
            matches.append(
                ProductMatch(
                    products=group,
                    confidence=best_confidence if matched_any else MatchConfidence.WEAK,
                    score=best_score if matched_any else 0.0,
                    match_basis=best_basis,
                )
            )

        return matches

    def _match_pair(self, left: NormalizedProduct, right: NormalizedProduct) -> ProductMatch | None:
        if not same_size(left.quantity_size, right.quantity_size):
            return None

        left_variant = variant_signature(left.product_name)
        right_variant = variant_signature(right.product_name)
        shared_variant_tokens = left_variant & right_variant
        if left_variant and right_variant and not shared_variant_tokens:
            return None

        left_upc = normalize_identifier(left.upc)
        right_upc = normalize_identifier(right.upc)
        if left_upc and right_upc and left_upc == right_upc:
            return ProductMatch(products=[left, right], confidence=MatchConfidence.EXACT, score=100.0, match_basis="upc")

        left_model = normalize_identifier(left.sku_model_number)
        right_model = normalize_identifier(right.sku_model_number)
        if left_model and right_model and left_model == right_model:
            return ProductMatch(
                products=[left, right],
                confidence=MatchConfidence.EXACT,
                score=98.0,
                match_basis="model_number",
            )

        brand_score = self._brand_size_score(left, right)
        if brand_score is not None:
            return brand_score

        title_score = similarity(canonicalize_text(left.product_name), canonicalize_text(right.product_name))
        if title_score >= 90:
            return ProductMatch(products=[left, right], confidence=MatchConfidence.STRONG, score=title_score, match_basis="fuzzy_title")
        if title_score >= 78:
            return ProductMatch(
                products=[left, right],
                confidence=MatchConfidence.POSSIBLE,
                score=title_score,
                match_basis="fuzzy_title",
            )
        if title_score >= 65:
            return ProductMatch(products=[left, right], confidence=MatchConfidence.WEAK, score=title_score, match_basis="fuzzy_title")
        return None

    def _brand_size_score(self, left: NormalizedProduct, right: NormalizedProduct) -> ProductMatch | None:
        if not left.brand or not right.brand:
            return None
        if canonicalize_text(left.brand) != canonicalize_text(right.brand):
            return None
        if not same_size(left.quantity_size, right.quantity_size):
            return None
        return ProductMatch(
            products=[left, right],
            confidence=MatchConfidence.STRONG,
            score=95.0,
            match_basis="brand_size",
        )
