"""Ask your licences: questions answered from everything the user has saved."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import check_chat_limit, get_db, get_llm, get_session_id, get_settings
from app.config import Settings
from app.core.errors import AppError, ErrorCode
from app.schemas.library import LibraryAnswer, LibraryRequest
from app.services.library.answer import ask_library
from app.services.library.embeddings import Embedder
from app.services.llm import LlmClient

router = APIRouter(prefix="/api/library", tags=["library"])


def get_embedder(request: Request) -> Embedder | None:
    return request.app.state.embedder


@router.post("/ask", response_model=LibraryAnswer, dependencies=[Depends(check_chat_limit)])
def ask(
    body: LibraryRequest,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LlmClient | None = Depends(get_llm),
    embedder: Embedder | None = Depends(get_embedder),
) -> LibraryAnswer:
    if llm is None:
        raise AppError(
            ErrorCode.LLM_UNAVAILABLE, "Questions are unavailable: no AI key is configured."
        )
    return ask_library(
        db,
        llm=llm,
        embedder=embedder,
        session_id=sid,
        question=body.question,
        model=settings.qa_model,
        top_k=settings.library_top_k,
    )
