"""Upload, select-a-licence, fetch, image, save and delete."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import (
    check_upload_limit,
    get_db,
    get_llm,
    get_ocr_fn,
    get_session_id,
    get_settings,
    get_store,
)
from app.config import Settings
from app.core.errors import AppError, ErrorCode
from app.db.cleanup import delete_document, purge_expired
from app.schemas.api import (
    DocumentState,
    DocumentSummary,
    SaveRequest,
    SaveResponse,
    SelectRequest,
)
from app.schemas.licence import Licence
from app.schemas.ocr import Box, OcrLine
from app.services import documents as docs
from app.services.image_io import NormalisedImage, crop_to_box, normalise_upload
from app.services.llm import LlmClient
from app.services.pipeline import process_image
from app.services.validation import licence_key, validate
from app.storage.image_store import ImageStore

router = APIRouter(prefix="/api/documents", tags=["documents"])

# Failures where reading the card automatically is not possible right now. The user still gets
# their document and a blank form instead of a dead end.
_DEGRADE_TO_MANUAL = {
    ErrorCode.LLM_TIMEOUT,
    ErrorCode.LLM_RATE_LIMITED,
    ErrorCode.LLM_BAD_OUTPUT,
    ErrorCode.LLM_UNAVAILABLE,
    ErrorCode.RATE_LIMITED,  # inside the pipeline this can only be the daily LLM budget
}


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    sid: str = Depends(get_session_id), db: Session = Depends(get_db)
) -> list[DocumentSummary]:
    return docs.list_summaries(db, sid)


@router.post("", response_model=DocumentState, dependencies=[Depends(check_upload_limit)])
def upload_document(
    file: UploadFile,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    llm: LlmClient | None = Depends(get_llm),
    ocr_fn: Callable[[bytes], list[OcrLine]] = Depends(get_ocr_fn),
) -> DocumentState:
    raw = file.file.read(settings.max_upload_bytes + 1)  # never buffer more than the cap
    image = normalise_upload(
        raw,
        max_bytes=settings.max_upload_bytes,
        max_pixels=settings.max_image_pixels,
        max_long_side=settings.max_long_side,
    )
    purge_expired(db, store)  # lazy cleanup: no scheduler needed
    return _process_and_store(
        db, store, settings, llm, ocr_fn, sid=sid, image=image, expect_single=False
    )


@router.post(
    "/{doc_id}/select", response_model=DocumentState, dependencies=[Depends(check_upload_limit)]
)
def select_licence(
    doc_id: str,
    body: SelectRequest,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    llm: LlmClient | None = Depends(get_llm),
    ocr_fn: Callable[[bytes], list[OcrLine]] = Depends(get_ocr_fn),
) -> DocumentState:
    """The upload held several licences: crop the chosen one and read it as its own document."""
    parent = docs.get_owned(db, doc_id, sid)
    candidates = parent.candidates_json or []
    if not candidates:
        raise AppError(ErrorCode.VALIDATION_ERROR, "This document has no licences to choose from.")
    if body.index >= len(candidates):
        raise AppError(ErrorCode.VALIDATION_ERROR, "That licence does not exist.", field="index")
    try:
        others = [Box.model_validate(c) for i, c in enumerate(candidates) if i != body.index]
        cropped = crop_to_box(
            store.read(parent.image_key),
            Box.model_validate(candidates[body.index]),
            avoid=others,  # do not pad into the neighbouring licence(s)
        )
    except FileNotFoundError:
        raise AppError(ErrorCode.NOT_FOUND, "Document not found.") from None
    return _process_and_store(
        db,
        store,
        settings,
        llm,
        ocr_fn,
        sid=sid,
        image=cropped,
        expect_single=True,
        parent_id=parent.id,
    )


@router.get("/{doc_id}", response_model=DocumentState)
def get_document(
    doc_id: str, sid: str = Depends(get_session_id), db: Session = Depends(get_db)
) -> DocumentState:
    return docs.to_state(db, docs.get_owned(db, doc_id, sid))


@router.get("/{doc_id}/image")
def get_image(
    doc_id: str,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_store),
) -> Response:
    doc = docs.get_owned(db, doc_id, sid)
    try:
        data = store.read(doc.image_key)
    except FileNotFoundError:
        raise AppError(ErrorCode.NOT_FOUND, "Document not found.") from None
    return Response(
        content=data, media_type=doc.mime, headers={"Cache-Control": "private, max-age=3600"}
    )


@router.put("/{doc_id}/record", response_model=SaveResponse)
def save_record(
    doc_id: str,
    body: SaveRequest,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
) -> SaveResponse:
    doc = docs.get_owned(db, doc_id, sid)
    if doc.candidates_json:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Pick one licence before saving.")
    extraction = docs.latest_extraction(db, doc)
    if extraction is None:
        raise AppError(ErrorCode.VALIDATION_ERROR, "There is nothing to save yet.")

    issues = validate(body.values)  # the server never trusts the client's validation
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Fix the highlighted fields before saving.",
            details=[i.model_dump() for i in errors],
        )
    warnings = [i for i in issues if i.severity == "warning"]
    if warnings and not body.acknowledged_warnings:
        raise AppError(
            ErrorCode.CONFIRMATION_REQUIRED,
            "Please review the warnings and confirm to save.",
            details=[w.model_dump() for w in warnings],
        )

    # One licence number per person: a number already on another of this session's licences is
    # refused (the database has a unique index too, which settles any race).
    new_key = licence_key(body.values.licence_number)
    if new_key:
        other = docs.find_by_licence_key(db, sid, new_key, exclude_id=doc.id)
        if other:
            raise docs.duplicate_licence_error(other.id, body.values.licence_number)

    ai_values = Licence.model_validate(extraction.validated_json).to_values()
    record, diff = docs.save_record(db, doc, ai=ai_values, user=body.values)
    return SaveResponse(saved_at=record.saved_at, changed_fields=list(diff), issues=issues)


@router.delete("/{doc_id}", status_code=204)
def delete_doc(
    doc_id: str,
    sid: str = Depends(get_session_id),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_store),
) -> Response:
    delete_document(db, store, docs.get_owned(db, doc_id, sid))
    return Response(status_code=204)


def _process_and_store(
    db: Session,
    store: ImageStore,
    settings: Settings,
    llm: LlmClient | None,
    ocr_fn: Callable[[bytes], list[OcrLine]],
    *,
    sid: str,
    image: NormalisedImage,
    expect_single: bool,
    parent_id: str | None = None,
) -> DocumentState:
    def manual(notice: str) -> DocumentState:
        doc = docs.create_document(
            db,
            store,
            session_id=sid,
            image=image,
            ocr=[],
            ttl_hours=settings.unsaved_ttl_hours,
            parent_id=parent_id,
        )
        docs.add_manual_entry(db, doc)
        return docs.to_state(db, doc, notice=notice)

    # The exact same image again: answer instantly, without spending a model call.
    duplicate = docs.find_duplicate_image(db, sid, image.sha256)
    if duplicate is not None:
        raise AppError(
            ErrorCode.DUPLICATE_IMAGE,
            "You have already uploaded this image.",
            extra={"existing_id": duplicate.id},
        )

    if llm is None:
        return manual("Automatic reading is not configured. Please fill in the form manually.")

    try:
        result = process_image(
            image,
            llm=llm,
            extraction_model=settings.extraction_model,
            escalation_model=settings.escalation_model,
            expect_single=expect_single,
            ocr_fn=ocr_fn,
        )
    except AppError as exc:
        if exc.code not in _DEGRADE_TO_MANUAL:
            raise  # e.g. NOT_A_LICENCE: the image itself is the problem
        return manual(f"{exc.message} You can fill in the form manually.")

    # A different photo of a licence that is already in the list: same number, same licence.
    number = result.licence.licence_number.value if result.licence else None
    key = licence_key(number)
    if key:
        existing = docs.find_by_licence_key(db, sid, key)
        if existing is not None:
            raise docs.duplicate_licence_error(existing.id, number)

    doc = docs.create_document(
        db,
        store,
        session_id=sid,
        image=image,
        ocr=result.ocr,
        ttl_hours=settings.unsaved_ttl_hours,
        candidates=result.candidates or None,
        parent_id=parent_id,
        key_of_licence=key,
    )
    docs.add_extraction(db, doc, result)
    return docs.to_state(db, doc)
