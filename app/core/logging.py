from __future__ import annotations

import logging

from app.core.config import AppConfig


def configure_logging(config: AppConfig | None = None) -> None:
    resolved_level = _resolve_log_level(config.log_level if config is not None else None)
    logging.basicConfig(
        level=resolved_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        force=True,
    )


def _resolve_log_level(log_level: str | None) -> int:
    if not log_level:
        return logging.INFO
    normalized = log_level.strip().upper()
    return getattr(logging, normalized, logging.INFO)
