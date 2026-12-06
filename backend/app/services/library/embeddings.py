"""Text embeddings (Gemini) behind a small protocol, so tests and the app share one code path.

Vectors are normalised to unit length here, so cosine similarity elsewhere is a plain dot product.
Errors use the same typed `AppError`s and retry policy as the generation client. Text sent for
embedding is licence data (PII), so it is never logged.
"""

import logging
import math
import time
from collections.abc import Callable, Sequence
from typing import Protocol

from google import genai
from google.genai import types

from app.core.errors import AppError, ErrorCode
from app.core.ratelimit import DailyBudget

# Same classification, backoff and safe-to-log failure detail as the generation client.
from app.services.llm import _backoff, _classify, _failure_detail

logger = logging.getLogger(__name__)

_BATCH = 100  # the API accepts up to 100 texts per request


class Embedder(Protocol):
    model_id: str  # changes when the model or vector size changes, which invalidates stored vectors

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def unit(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [round(x / norm, 6) for x in vector]


class GeminiEmbedder:
    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        dimensions: int,
        timeout_s: float = 30.0,
        max_attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self._model, self._dimensions = model, dimensions
        self._max_attempts, self._sleep = max_attempts, sleep
        self.model_id = f"{model}@{dimensions}"

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH):
            vectors += self._embed(list(texts[start : start + _BATCH]), "RETRIEVAL_DOCUMENT")
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        config = types.EmbedContentConfig(
            task_type=task_type, output_dimensionality=self._dimensions
        )
        last: AppError | None = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._client.models.embed_content(
                    model=self._model, contents=texts, config=config
                )
            except Exception as exc:  # noqa: BLE001 - classified below
                error, retryable = _classify(exc)
                last = error
                logger.warning(
                    "Embedding call failed: %s (attempt %d): %s",
                    error.code.value,
                    attempt,
                    _failure_detail(exc),
                )
                if not retryable or attempt == self._max_attempts:
                    raise error from None
                self._sleep(_backoff(attempt))
                continue
            vectors = [unit(e.values or []) for e in response.embeddings or []]
            if len(vectors) != len(texts) or not all(vectors):
                raise AppError(ErrorCode.LLM_BAD_OUTPUT, "The embedding service gave no result.")
            return vectors
        raise last or AppError(ErrorCode.LLM_UNAVAILABLE, "The AI service is unavailable.")


class BudgetedEmbedder:
    """Counts every embedding request against the same daily cap as generation calls."""

    def __init__(self, inner: Embedder, budget: DailyBudget) -> None:
        self._inner, self._budget = inner, budget
        self.model_id = inner.model_id

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self._budget.consume()
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        self._budget.consume()
        return self._inner.embed_query(text)


def build_embedder(api_key: str | None, *, model: str, dimensions: int) -> Embedder | None:
    """None when no key is configured: retrieval then falls back to keyword search alone."""
    return GeminiEmbedder(api_key, model=model, dimensions=dimensions) if api_key else None
