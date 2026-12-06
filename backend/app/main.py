"""FastAPI application factory."""

import shutil
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, documents, library, validate
from app.api.deps import Limiters
from app.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode, error_response, register_error_handlers
from app.core.ratelimit import BudgetedLlm, DailyBudget, RateLimiter
from app.db.cleanup import purge_expired
from app.db.session import init_db, make_engine, make_session_factory
from app.schemas.ocr import OcrLine
from app.services.library.embeddings import BudgetedEmbedder, Embedder, build_embedder
from app.services.llm import LlmClient, build_llm_client
from app.services.ocr import run_ocr
from app.spa import SpaStaticFiles
from app.storage.image_store import LocalDiskStore

# Multipart framing and form fields add a little on top of the file itself.
_BODY_OVERHEAD = 64 * 1024

# The JSON API (and the stored images it serves) never needs to load anything.
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
# The app: everything from our own origin only. Inline *styles* are allowed because the UI sets
# per-element sizes and highlight positions; scripts stay strictly same-origin.
_APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
_DOCS_PATHS = ("/docs", "/redoc")  # Swagger UI loads assets from a CDN, so it gets no CSP


def create_app(
    settings: Settings | None = None,
    *,
    llm: LlmClient | None = None,
    ocr_fn: Callable[[bytes], list[OcrLine]] | None = None,
    embedder: Embedder | None = None,
) -> FastAPI:
    """`llm`, `ocr_fn` and `embedder` can be injected (tests do); by default they come from the
    settings."""
    settings = settings or get_settings()

    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    store = LocalDiskStore(settings.uploads_dir)

    key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    budget = DailyBudget(settings.daily_llm_call_cap)  # one cap for generation and embedding
    inner_llm = llm if llm is not None else build_llm_client(key)
    budgeted = BudgetedLlm(inner_llm, budget) if inner_llm else None
    inner_embedder = embedder or build_embedder(
        key, model=settings.embedding_model, dimensions=settings.embedding_dimensions
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        init_db(engine)
        with session_factory() as db:
            purge_expired(db, store)
        yield
        engine.dispose()

    app = FastAPI(title="Licence AI", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.store = store
    app.state.llm = budgeted
    app.state.embedder = BudgetedEmbedder(inner_embedder, budget) if inner_embedder else None
    app.state.ocr_fn = ocr_fn or run_ocr
    # Per-IP limits are looser than per-session ones: several people can share one address.
    app.state.limiters = Limiters(
        upload_ip=RateLimiter(settings.upload_limit_per_min * 3),
        upload_session=RateLimiter(settings.upload_limit_per_min),
        chat_ip=RateLimiter(settings.chat_limit_per_min * 3),
        chat_session=RateLimiter(settings.chat_limit_per_min),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,  # the session cookie must be sent cross-origin in dev
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def reject_oversized_bodies(request: Request, call_next) -> Response:
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > settings.max_upload_bytes + _BODY_OVERHEAD:
            return error_response(ErrorCode.FILE_TOO_LARGE, "The upload is too large.")
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        path = request.url.path
        if not path.startswith(_DOCS_PATHS):
            csp = _API_CSP if path.startswith("/api") else _APP_CSP
            response.headers.setdefault("Content-Security-Policy", csp)
        if settings.cookie_secure:  # only meaningful (and only safe) when served over HTTPS
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    register_error_handlers(app)
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(library.router)
    app.include_router(validate.router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "ocr": shutil.which("tesseract") is not None,
            "llm": app.state.llm is not None,
        }

    @app.api_route(
        "/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False
    )
    def unknown_api_route(path: str) -> None:
        raise AppError(ErrorCode.NOT_FOUND, "Not found.")

    # Registered last so it never shadows the API. App routes fall back to index.html.
    if settings.static_dir is not None:
        app.mount("/", SpaStaticFiles(directory=settings.static_dir, html=True), name="ui")

    return app
