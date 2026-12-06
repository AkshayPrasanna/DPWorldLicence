"""Thin wrapper around the Gemini API.

Everything else in the app talks to the `LlmClient` protocol, so the pipeline and Q&A are tested
with a fake and the provider can be swapped in one place.

Error policy: transient failures (rate limit, 5xx, timeout) are retried with backoff; permanent
ones (bad key, unknown model) are not. Everything is mapped to a typed `AppError`. Prompts and
responses contain licence data (PII), so they are never logged.
"""

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ImagePart:
    data: bytes
    mime: str


class LlmClient(Protocol):
    def generate_structured(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        schema: type[T],
        image: ImagePart | None = None,
    ) -> T: ...


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout_s: float = 60.0,
        max_attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self._max_attempts = max_attempts
        self._sleep = sleep

    def generate_structured(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        schema: type[T],
        image: ImagePart | None = None,
    ) -> T:
        contents: list = []
        if image is not None:
            contents.append(types.Part.from_bytes(data=image.data, mime_type=image.mime))
        contents.append(prompt)
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=schema,
        )

        text = self._call_with_retries(model, contents, config)
        try:
            return schema.model_validate_json(text)
        except ValidationError:
            # Do not include the error text: it would echo document contents into logs.
            raise AppError(
                ErrorCode.LLM_BAD_OUTPUT, "The AI returned an unusable response."
            ) from None

    def _call_with_retries(self, model: str, contents: list, config: types.GenerateContentConfig):
        last: AppError | None = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._client.models.generate_content(
                    model=model, contents=contents, config=config
                )
            except Exception as exc:  # noqa: BLE001 - classified below
                error, retryable = _classify(exc)
                last = error
                logger.warning(
                    "LLM call failed: %s (attempt %d): %s",
                    error.code.value,
                    attempt,
                    _failure_detail(exc),
                )
                if not retryable or attempt == self._max_attempts:
                    raise error from None
                self._sleep(_backoff(attempt))
                continue

            text = (response.text or "").strip()
            if not text:  # blocked by safety filters, or an empty candidate
                raise AppError(ErrorCode.LLM_BAD_OUTPUT, "The AI returned an empty response.")
            return text
        raise last or AppError(ErrorCode.LLM_UNAVAILABLE, "The AI service is unavailable.")


def _classify(exc: Exception) -> tuple[AppError, bool]:
    """Map an SDK/network exception to (AppError, is_retryable)."""
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return AppError(ErrorCode.LLM_TIMEOUT, "The AI took too long to respond."), True
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code == 429:
            return AppError(
                ErrorCode.LLM_RATE_LIMITED, "The AI service is busy. Please retry shortly."
            ), True
        if isinstance(code, int) and code >= 500:
            return AppError(ErrorCode.LLM_UNAVAILABLE, "The AI service is unavailable."), True
        # 400/401/403/404: bad key, missing permission, unknown model. Retrying cannot help.
        return AppError(
            ErrorCode.LLM_UNAVAILABLE, "The AI service rejected the request (check API key/model)."
        ), False
    if isinstance(exc, (httpx.TransportError, ConnectionError)):
        return AppError(ErrorCode.LLM_UNAVAILABLE, "Could not reach the AI service."), True
    return AppError(ErrorCode.LLM_UNAVAILABLE, "The AI service failed unexpectedly."), False


def _failure_detail(exc: Exception) -> str:
    """A reason that is safe to log.

    Google's API errors describe how the *request was set up* (bad key, retired model, rejected
    schema) and do not echo document content, so they are worth logging: a retired model once
    looked identical to a bad key without this. Any other exception could carry arbitrary text
    (potentially licence data), so only its type is logged.
    """
    if isinstance(exc, genai_errors.APIError):
        status = getattr(exc, "status", None) or ""
        message = (getattr(exc, "message", None) or "").replace("\n", " ")[:300]
        return f"{exc.code} {status}: {message}"
    return type(exc).__name__


def _backoff(attempt: int) -> float:
    return 1.0 * (2 ** (attempt - 1)) + random.uniform(0, 0.4)


def build_llm_client(api_key: str | None) -> LlmClient | None:
    """None when no key is configured: callers then degrade to manual entry."""
    return GeminiClient(api_key) if api_key else None
