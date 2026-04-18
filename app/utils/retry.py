from __future__ import annotations

from collections.abc import Callable
import time
from typing import TypeVar

T = TypeVar("T")


def with_retries(
    operation: Callable[[], T],
    retry_count: int,
    backoff_seconds: float = 0.5,
    retry_exceptions: tuple[type[Exception], ...] = (Exception,),
) -> T:
    attempts = 0
    while True:
        try:
            return operation()
        except retry_exceptions:
            attempts += 1
            if attempts > retry_count:
                raise
            time.sleep(backoff_seconds * (2 ** (attempts - 1)))
