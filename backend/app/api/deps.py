"""FastAPI dependencies: settings, DB session, storage, LLM, session identity, rate limits."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.ratelimit import RateLimiter
from app.core.security import client_ip, resolve_session
from app.schemas.ocr import OcrLine
from app.services.llm import LlmClient
from app.storage.image_store import ImageStore


@dataclass
class Limiters:
    upload_ip: RateLimiter
    upload_session: RateLimiter
    chat_ip: RateLimiter
    chat_session: RateLimiter


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_store(request: Request) -> ImageStore:
    return request.app.state.store


def get_llm(request: Request) -> LlmClient | None:
    return request.app.state.llm


def get_ocr_fn(request: Request) -> Callable[[bytes], list[OcrLine]]:
    return request.app.state.ocr_fn


def get_limiters(request: Request) -> Limiters:
    return request.app.state.limiters


def get_session_id(
    request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> str:
    return resolve_session(request, response, settings)


def check_upload_limit(
    request: Request, sid: str = Depends(get_session_id), lim: Limiters = Depends(get_limiters)
) -> None:
    lim.upload_ip.check(client_ip(request))
    lim.upload_session.check(sid)


def check_chat_limit(
    request: Request, sid: str = Depends(get_session_id), lim: Limiters = Depends(get_limiters)
) -> None:
    lim.chat_ip.check(client_ip(request))
    lim.chat_session.check(sid)
