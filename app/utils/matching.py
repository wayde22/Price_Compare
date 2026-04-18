from __future__ import annotations

import re

from rapidfuzz import fuzz


def similarity(left: str, right: str) -> float:
    return float(fuzz.token_set_ratio(left, right))


TOKEN_RE = re.compile(r"[a-z0-9]+")
SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]+)")


def canonicalize_text(value: str) -> str:
    return " ".join(TOKEN_RE.findall(value.lower()))


def normalize_identifier(value: str | None) -> str | None:
    if not value:
        return None
    normalized = re.sub(r"[^a-z0-9]", "", value.lower())
    return normalized or None


def extract_size_signature(value: str | None) -> tuple[str, str] | None:
    if not value:
        return None
    match = SIZE_RE.search(value.lower())
    if match is None:
        return None
    return (match.group(1), match.group(2))


def same_size(left: str | None, right: str | None) -> bool:
    left_signature = extract_size_signature(left)
    right_signature = extract_size_signature(right)
    if left_signature is None or right_signature is None:
        return True
    return left_signature == right_signature


def variant_signature(product_name: str) -> set[str]:
    tokens = set(canonicalize_text(product_name).split())
    stop_words = {"and", "with", "for", "the", "a", "an", "kit", "pack"}
    return {token for token in tokens if token not in stop_words}
