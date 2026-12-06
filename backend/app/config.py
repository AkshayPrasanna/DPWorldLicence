"""Application settings, loaded from environment variables / backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # LLM. The key is optional so the app (and tests) can start without it;
    # extraction/Q&A report LLM_UNAVAILABLE-style errors when it is missing.
    gemini_api_key: SecretStr | None = None
    extraction_model: str = "gemini-3.5-flash-lite"
    qa_model: str = "gemini-3.5-flash-lite"
    escalation_model: str | None = None

    # "Ask your licences" (retrieval over saved licences). The embedding model turns each saved
    # licence and each question into a vector; `library_top_k` is how many licences the answering
    # model is shown per question.
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    library_top_k: int = 8

    # Storage. Relative paths resolve from the backend/ directory.
    data_dir: Path = Path("data")

    # Upload limits
    max_upload_bytes: int = 8 * 1024 * 1024
    max_image_pixels: int = 40_000_000  # decompression-bomb guard
    max_long_side: int = 2000  # stored image is downscaled to this

    # Lifetime of documents the user never saved
    unsaved_ttl_hours: int = 24

    # Abuse / cost controls. Limits apply per client IP and, separately, per session.
    daily_llm_call_cap: int = 200
    upload_limit_per_min: int = 10
    chat_limit_per_min: int = 30
    cookie_secure: bool = False  # set true when served over HTTPS

    # Comma-separated list (kept as a string so env parsing stays simple)
    cors_origins: str = "http://localhost:5173"

    # Built frontend to serve at "/". Defaults to ../frontend/dist when that folder exists
    # (in development the Vite dev server serves the UI instead).
    frontend_dir: Path | None = None

    @field_validator("escalation_model", mode="before")
    @classmethod
    def _blank_to_none(cls, v: str | None) -> str | None:
        return v or None

    @property
    def resolved_data_dir(self) -> Path:
        path = self.data_dir if self.data_dir.is_absolute() else BACKEND_DIR / self.data_dir
        return path.resolve()

    @property
    def uploads_dir(self) -> Path:
        return self.resolved_data_dir / "uploads"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.resolved_data_dir / 'app.db'}"

    @property
    def static_dir(self) -> Path | None:
        path = self.frontend_dir or BACKEND_DIR.parent / "frontend" / "dist"
        return path if (path / "index.html").is_file() else None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
