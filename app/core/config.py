from __future__ import annotations

import os
from pathlib import Path
import tomllib

from pydantic import BaseModel, Field


class AppConfig(BaseModel):
    request_timeout: float = 10.0
    retry_count: int = 3
    rate_limit_delay: float = 0.5
    log_level: str = "INFO"
    user_agent: str = "price-compare/0.1.0"
    enabled_stores: list[str] = Field(
        default_factory=lambda: ["walmart", "kroger", "home_depot", "menards"]
    )
    database_path: str = "data/price_compare_storage.sqlite3"
    default_zip_code: str = "60601"
    use_live_kroger_api: bool = False
    kroger_api_base_url: str = "https://api.kroger.com/v1"
    kroger_client_id: str | None = None
    kroger_client_secret: str | None = None
    kroger_scope: str = "product.compact"
    kroger_search_limit: int = 10
    use_live_walmart_api: bool = False
    walmart_api_base_url: str = "https://marketplace.walmartapis.com/v3"
    walmart_client_id: str | None = None
    walmart_client_secret: str | None = None
    walmart_search_limit: int = 10


def load_config(config_path: Path | None = None) -> AppConfig:
    config_data: dict[str, object]
    if config_path is None:
        project_root = Path(__file__).resolve().parents[2]
        explicit_path = project_root / "config" / "settings.toml"
        example_path = project_root / "config" / "settings.toml.example"

        if explicit_path.exists():
            config_path = explicit_path
        elif example_path.exists():
            config_path = example_path
        else:
            config_data = {}
            return AppConfig.model_validate(_apply_environment_overrides(config_data))

    with config_path.open("rb") as handle:
        config_data = tomllib.load(handle)
    return AppConfig.model_validate(_apply_environment_overrides(config_data))


def _apply_environment_overrides(config_data: dict[str, object]) -> dict[str, object]:
    resolved = dict(config_data)
    overrides: dict[str, object] = {
        "user_agent": os.getenv("PRICE_COMPARE_USER_AGENT"),
        "kroger_client_id": os.getenv("KROGER_CLIENT_ID"),
        "kroger_client_secret": os.getenv("KROGER_CLIENT_SECRET"),
        "kroger_scope": os.getenv("KROGER_SCOPE"),
        "kroger_api_base_url": os.getenv("KROGER_API_BASE_URL"),
        "use_live_kroger_api": _env_bool(os.getenv("USE_LIVE_KROGER_API")),
        "walmart_client_id": os.getenv("WALMART_CLIENT_ID"),
        "walmart_client_secret": os.getenv("WALMART_CLIENT_SECRET"),
        "walmart_api_base_url": os.getenv("WALMART_API_BASE_URL"),
        "use_live_walmart_api": _env_bool(os.getenv("USE_LIVE_WALMART_API")),
    }
    for key, value in overrides.items():
        if value is not None:
            resolved[key] = value
    return resolved


def _env_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return None
