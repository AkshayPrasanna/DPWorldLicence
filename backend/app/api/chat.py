"""Ask the document: chat history and new questions."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import check_chat_limit, get_db, get_llm, get_session_id, get_settings, get_store
from app.config import Settings
from app.core.errors import AppError, ErrorCode
from app.db.models import ChatMessage
from app.schemas.api import ChatAnswer, ChatMessageOut, ChatRequest, Citation
from app.schemas.licence import Licence
from app.services import documents as docs
from app.services.llm import ImagePart, LlmClient
from app.services.qa import MAX_HISTORY_TURNS, HistoryTurn, ask
from app.storage.image_store import ImageStore

router = APIRouter(prefix="/api/documents/{doc_id}/chat", tags=["chat"])


@router.get("", response_model=list[ChatMessageOut])
def chat_history(
    doc_id: str, sid: str = Depends(get_session_id), db: Session = Depends(get_db)
) -> list[ChatMessageOut]:
    doc = docs.get_owned(db, doc_id, sid)
    return [
        ChatMessageOut(
            id=m.id,
            role=m.role,  # type: ignore[arg-type]
            content=m.content,
            found=m.found,
            citations=[Citation.model_validate(c) for c in (m.citations_json or [])],
            created_at=m.created_at,
        )
        for m in doc.messages
    ]


@router.post("", response_model=ChatAnswer, dependencies=[Depends(check_chat_limit)])
def ask_question(
    doc_id: str,
    body: ChatRequest,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    llm: LlmClient | None = Depends(get_llm),
) -> ChatAnswer:
    doc = docs.get_owned(db, doc_id, sid)
    if doc.candidates_json:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Pick one licence before asking questions.")
    if llm is None:
        raise AppError(
            ErrorCode.LLM_UNAVAILABLE, "Questions are unavailable: no AI key is configured."
        )
    try:
        image = ImagePart(data=store.read(doc.image_key), mime=doc.mime)
    except FileNotFoundError:
        raise AppError(ErrorCode.NOT_FOUND, "Document not found.") from None

    # Ground on the document's own reading, not on the user's later edits (see qa.py).
    extraction = docs.latest_extraction(db, doc)
    licence = (
        Licence.model_validate(extraction.validated_json)
        if extraction is not None and extraction.model != "none"
        else None
    )
    # History comes from our own stored messages, never from the client.
    history = [HistoryTurn(m.role, m.content) for m in doc.messages[-MAX_HISTORY_TURNS:]]

    result = ask(
        llm,
        model=settings.qa_model,
        image=image,
        ocr=docs.ocr_lines(doc),
        licence=licence,
        question=body.question,
        history=history,
    )

    # Store the exchange only after a successful answer, so a failed call can simply be retried.
    db.add(ChatMessage(document_id=doc.id, role="user", content=body.question))
    answer = ChatMessage(
        document_id=doc.id,
        role="assistant",
        content=result.answer,
        found=result.found,
        citations_json=[c.model_dump(mode="json") for c in result.citations],
    )
    db.add(answer)
    db.commit()

    return ChatAnswer(
        message_id=answer.id,
        answer=result.answer,
        found=result.found,
        grounded=result.grounded,
        citations=result.citations,
    )
