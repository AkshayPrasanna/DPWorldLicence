"""Typed application errors and the JSON error envelope returned by the API.

Every error response has the shape:
    {"error": {"code": "<ErrorCode>", "message": "<safe text>", "field": "<optional>"}}
Messages are written for end users and never contain stack traces or document contents.
"""

import logging
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    IMAGE_UNREADABLE = "IMAGE_UNREADABLE"
    NOT_A_LICENCE = "NOT_A_LICENCE"
    OCR_UNAVAILABLE = "OCR_UNAVAILABLE"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    LLM_RATE_LIMITED = "LLM_RATE_LIMITED"
    LLM_BAD_OUTPUT = "LLM_BAD_OUTPUT"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    NOT_FOUND = "NOT_FOUND"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    DUPLICATE_LICENCE = "DUPLICATE_LICENCE"
    DUPLICATE_IMAGE = "DUPLICATE_IMAGE"
    INTERNAL = "INTERNAL"


_STATUS: dict[ErrorCode, int] = {
    ErrorCode.UNSUPPORTED_TYPE: 415,
    ErrorCode.FILE_TOO_LARGE: 413,
    ErrorCode.IMAGE_UNREADABLE: 422,
    ErrorCode.NOT_A_LICENCE: 422,
    ErrorCode.OCR_UNAVAILABLE: 503,
    ErrorCode.LLM_TIMEOUT: 504,
    ErrorCode.LLM_RATE_LIMITED: 429,
    ErrorCode.LLM_BAD_OUTPUT: 502,
    ErrorCode.LLM_UNAVAILABLE: 503,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFIRMATION_REQUIRED: 409,
    ErrorCode.DUPLICATE_LICENCE: 409,
    ErrorCode.DUPLICATE_IMAGE: 409,
    ErrorCode.INTERNAL: 500,
}


class AppError(Exception):
    """An expected, user-presentable failure."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        field: str | None = None,
        details: list[dict] | None = None,
        extra: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        self.details = details
        self.extra = extra or {}  # extra top-level fields, e.g. the id of the existing duplicate
        self.status_code = _STATUS[code]


def _envelope(code: ErrorCode, message: str, field: str | None = None, **extra: object) -> dict:
    body: dict = {"code": code.value, "message": message}
    if field:
        body["field"] = field
    body.update(extra)
    return {"error": body}


def error_response(code: ErrorCode, message: str) -> JSONResponse:
    return JSONResponse(status_code=_STATUS[code], content=_envelope(code, message))


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        extra = {**exc.extra, **({"details": exc.details} if exc.details else {})}
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.code, exc.message, exc.field, **extra),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Report field paths and messages only. Pydantic's `input` echoes user data back, so drop it.
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
            for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_envelope(
                ErrorCode.VALIDATION_ERROR, "The request was not valid.", details=details
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        # Log the exception type only: tracebacks and messages can contain document text (PII).
        logger.error("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_envelope(ErrorCode.INTERNAL, "Something went wrong. Please try again."),
        )
