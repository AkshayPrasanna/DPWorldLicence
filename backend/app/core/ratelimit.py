"""Small in-memory rate limiting and LLM-call budget.

Single-process and non-persistent on purpose: enough to stop a runaway client or a public demo
from burning the API quota, without extra infrastructure. Behind a reverse proxy, configure
the proxy to pass the real client address (we use `request.client.host`).
"""

import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Lock
from typing import TypeVar

from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode
from app.services.llm import ImagePart, LlmClient

T = TypeVar("T", bound=BaseModel)


class RateLimiter:
    """Sliding-window limiter: at most `limit` hits per `window_s` seconds for each key."""

    _MAX_KEYS = 10_000

    def __init__(
        self, limit: int, window_s: float = 60.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit, self._window, self._clock = limit, window_s, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            if len(self._hits) > self._MAX_KEYS:
                self._hits = {
                    k: q for k, q in self._hits.items() if q and q[-1] > now - self._window
                }
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= self._limit:
                retry_in = max(int(hits[0] + self._window - now) + 1, 1)
                raise AppError(
                    ErrorCode.RATE_LIMITED,
                    f"Too many requests. Please try again in {retry_in}s.",
                )
            hits.append(now)


class DailyBudget:
    """A global cap on LLM calls per UTC day (cost / quota protection)."""

    def __init__(self, cap: int, today: Callable[[], str] | None = None) -> None:
        self._cap = cap
        self._today = today or (lambda: datetime.now(UTC).date().isoformat())
        self._day, self._used = self._today(), 0
        self._lock = Lock()

    def consume(self) -> None:
        with self._lock:
            day = self._today()
            if day != self._day:
                self._day, self._used = day, 0
            if self._used >= self._cap:
                raise AppError(
                    ErrorCode.RATE_LIMITED,
                    "The daily limit for AI requests has been reached. Please try again tomorrow.",
                )
            self._used += 1

    @property
    def used(self) -> int:
        return self._used


class BudgetedLlm:
    """Wraps an LlmClient so every individual model call (including retries) is counted."""

    def __init__(self, inner: LlmClient, budget: DailyBudget) -> None:
        self._inner, self._budget = inner, budget

    def generate_structured(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        schema: type[T],
        image: ImagePart | None = None,
    ) -> T:
        self._budget.consume()
        return self._inner.generate_structured(
            model=model, system=system, prompt=prompt, schema=schema, image=image
        )
