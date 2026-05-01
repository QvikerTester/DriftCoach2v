from collections.abc import Callable
from time import sleep
from typing import TypeVar

T = TypeVar("T")


def with_retries(func: Callable[[], T], attempts: int = 3, backoff_seconds: float = 0.5) -> T:
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < attempts:
                sleep(backoff_seconds * attempt)
    if last_exc is None:
        raise RuntimeError("Retry wrapper failed without exception.")
    raise last_exc
