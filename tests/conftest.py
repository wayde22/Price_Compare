from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest


@pytest.fixture
def workspace_db_path() -> str:
    base_dir = Path(__file__).resolve().parents[1] / "data" / "test_runs"
    base_dir.mkdir(parents=True, exist_ok=True)
    return str(base_dir / f"{uuid4().hex}.sqlite3")


@pytest.fixture
def workspace_temp_dir() -> Path:
    base_dir = Path(__file__).resolve().parents[1] / "data" / "tmp"
    temp_dir = base_dir / uuid4().hex
    temp_dir.mkdir(parents=True, exist_ok=True)
    return temp_dir
