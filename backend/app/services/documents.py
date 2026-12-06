"""Persistence for documents, extractions and saved records, and the DocumentState view.

Route handlers stay thin: they validate input, call into here, and return the result.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, ErrorCode
from app.db.models import Document, Extraction, Record
from app.schemas.api import (
    DocumentKind,
    DocumentOut,
    DocumentState,
    DocumentSummary,
    ExtractionOut,
    Outcome,
)
from app.schemas.licence import SCALAR_FIELDS, Licence, LicenceValues
from app.schemas.ocr import Box, OcrLine
from app.services.image_io import NormalisedImage
from app.services.pipeline import PipelineResult
from app.services.validation import licence_key
from app.storage.image_store import ImageStore

_ID_LEN = 32


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns datetimes without a timezone. Everything we store is UTC, so say so: a naive
    timestamp in JSON would be read by a browser as *local* time and shown hours out."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def get_owned(db: Session, doc_id: str, session_id: str) -> Document:
    """Fetch a document only if it belongs to this session. Anything else is a plain 404."""
    doc = None
    if len(doc_id) == _ID_LEN and all(c in "0123456789abcdef" for c in doc_id):
        doc = db.scalar(
            select(Document).where(Document.id == doc_id, Document.session_id == session_id)
        )
    if doc is None:
        raise AppError(ErrorCode.NOT_FOUND, "Document not found.")
    return doc


def duplicate_licence_error(existing_id: str | None, number: str | None = None) -> AppError:
    which = f"A licence with number {number}" if number else "This licence"
    return AppError(
        ErrorCode.DUPLICATE_LICENCE,
        f"{which} is already in your list.",
        extra={"existing_id": existing_id},
    )


def find_by_licence_key(
    db: Session, session_id: str, key: str, *, exclude_id: str | None = None
) -> Document | None:
    stmt = select(Document).where(Document.session_id == session_id, Document.licence_key == key)
    if exclude_id:
        stmt = stmt.where(Document.id != exclude_id)
    return db.scalar(stmt)


def find_duplicate_image(db: Session, session_id: str, sha256: str) -> Document | None:
    """The same image uploaded before in this session, if it holds anything worth opening.

    A blank form made because automatic reading failed does not count: uploading the same file
    again is then a legitimate retry, not a duplicate.
    """
    rows = db.scalars(
        select(Document)
        .where(Document.session_id == session_id, Document.sha256 == sha256)
        .options(selectinload(Document.extractions), selectinload(Document.record))
        .order_by(Document.created_at)
    ).all()
    for doc in rows:
        extraction = max(doc.extractions, key=lambda e: e.id, default=None)
        blank = extraction is not None and extraction.model == "none" and doc.record is None
        if not blank:
            return doc
    return None


def create_document(
    db: Session,
    store: ImageStore,
    *,
    session_id: str,
    image: NormalisedImage,
    ocr: list[OcrLine],
    ttl_hours: int,
    candidates: list[Box] | None = None,
    parent_id: str | None = None,
    key_of_licence: str | None = None,
) -> Document:
    key = store.save(image.data, image.ext)
    try:
        doc = Document(
            id=uuid.uuid4().hex,
            session_id=session_id,
            image_key=key,
            sha256=image.sha256,
            mime=image.mime,
            width=image.width,
            height=image.height,
            ocr_json=[line.model_dump() for line in ocr],
            candidates_json=[c.model_dump() for c in candidates] if candidates else None,
            parent_id=parent_id,
            licence_key=key_of_licence,
            expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
        )
        db.add(doc)
        db.commit()
    except IntegrityError:
        # Two uploads of the same licence raced past the check: the unique index decides.
        db.rollback()
        store.delete(key)
        existing = find_by_licence_key(db, session_id, key_of_licence) if key_of_licence else None
        raise duplicate_licence_error(existing.id if existing else None) from None
    except Exception:
        db.rollback()
        store.delete(key)  # never leave an orphaned image behind
        raise
    return doc


def add_extraction(db: Session, doc: Document, result: PipelineResult) -> None:
    if result.licence is None:
        return
    db.add(
        Extraction(
            document_id=doc.id,
            model=result.model,
            prompt_version=result.prompt_version,
            raw_json=result.raw,
            validated_json=result.licence.model_dump(),
            issues_json=[i.model_dump() for i in result.issues],
            meta_json={"ocr_available": result.ocr_available, "escalated": result.escalated},
            latency_ms=result.latency_ms,
        )
    )
    db.commit()


def add_manual_entry(db: Session, doc: Document) -> None:
    """Record that automatic reading was unavailable: a blank licence for the user to fill in."""
    db.add(
        Extraction(
            document_id=doc.id,
            model="none",
            prompt_version="none",
            raw_json=None,
            validated_json=Licence.empty().model_dump(),
            issues_json=[],
            meta_json={"ocr_available": False, "escalated": False},
        )
    )
    db.commit()


def latest_extraction(db: Session, doc: Document) -> Extraction | None:
    return db.scalar(
        select(Extraction).where(Extraction.document_id == doc.id).order_by(Extraction.id.desc())
    )


def to_state(db: Session, doc: Document, *, notice: str | None = None) -> DocumentState:
    record = db.get(Record, doc.id)
    extraction = latest_extraction(db, doc)

    outcome: Outcome
    extraction_out: ExtractionOut | None = None
    if doc.candidates_json:
        outcome = "multiple_licences"
    elif extraction is not None:
        outcome = "manual_entry" if extraction.model == "none" else "extracted"
        meta: dict[str, Any] = extraction.meta_json or {}
        extraction_out = ExtractionOut(
            licence=Licence.model_validate(extraction.validated_json),
            issues=extraction.issues_json or [],
            model=extraction.model,
            prompt_version=extraction.prompt_version,
            ocr_available=bool(meta.get("ocr_available")),
            escalated=bool(meta.get("escalated")),
        )
    else:  # should not happen; treat as a blank form rather than failing the request
        outcome = "manual_entry"

    return DocumentState(
        outcome=outcome,
        document=document_out(doc, saved=record is not None),
        extraction=extraction_out,
        candidates=[Box.model_validate(c) for c in doc.candidates_json]
        if doc.candidates_json
        else None,
        notice=notice,
        saved_values=LicenceValues.model_validate(record.corrected_json) if record else None,
        saved_at=as_utc(record.saved_at) if record else None,
    )


def document_out(doc: Document, *, saved: bool) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        width=doc.width,
        height=doc.height,
        created_at=as_utc(doc.created_at),
        saved=saved,
        parent_id=doc.parent_id,
        image_url=f"/api/documents/{doc.id}/image",
    )


def ocr_lines(doc: Document) -> list[OcrLine]:
    return [OcrLine.model_validate(line) for line in (doc.ocr_json or [])]


def compute_diff(ai: LicenceValues, user: LicenceValues) -> dict[str, dict[str, Any]]:
    """What the human changed relative to the AI reading: {field: {"ai": ..., "user": ...}}."""
    diff: dict[str, dict[str, Any]] = {}
    for name in SCALAR_FIELDS:
        before, after = _blank(getattr(ai, name)), _blank(getattr(user, name))
        if before != after:
            diff[name] = {"ai": getattr(ai, name), "user": getattr(user, name)}
    for name in ("vehicle_classes", "other_fields"):
        before = [x.model_dump() for x in getattr(ai, name)]
        after = [x.model_dump() for x in getattr(user, name)]
        if before != after:
            diff[name] = {"ai": before, "user": after}
    return diff


def _blank(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def save_record(
    db: Session, doc: Document, *, ai: LicenceValues, user: LicenceValues
) -> tuple[Record, dict]:
    diff = compute_diff(ai, user)
    record = db.get(Record, doc.id)
    if record is None:
        record = Record(document_id=doc.id)
        db.add(record)
    record.extracted_json = ai.model_dump()
    record.corrected_json = user.model_dump()
    record.diff_json = diff
    record.saved_at = datetime.now(UTC)
    doc.expires_at = None  # saving means "keep": the document no longer expires
    doc.licence_key = licence_key(user.licence_number)  # the user's value is the identity now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        other = (
            find_by_licence_key(db, doc.session_id, doc.licence_key or "", exclude_id=doc.id)
            if user.licence_number
            else None
        )
        raise duplicate_licence_error(other.id if other else None, user.licence_number) from None
    return record, diff


def list_summaries(db: Session, session_id: str) -> list[DocumentSummary]:
    """Everything this session has uploaded, newest first.

    An image holding several licences is listed only while the user still has to pick one. Once
    a licence has been picked from it, the licences themselves are listed instead of the source.
    """
    has_children = select(Document.parent_id).where(
        Document.session_id == session_id, Document.parent_id.is_not(None)
    )
    rows = db.scalars(
        select(Document)
        .where(Document.session_id == session_id, Document.id.not_in(has_children))
        .options(selectinload(Document.extractions), selectinload(Document.record))
        .order_by(Document.created_at.desc())
    ).all()
    return [_summary(doc) for doc in rows]


def _summary(doc: Document) -> DocumentSummary:
    record = doc.record
    extraction = max(doc.extractions, key=lambda e: e.id, default=None)

    kind: DocumentKind
    if doc.candidates_json:
        kind = "needs_selection"
    elif extraction is not None and extraction.model == "none":
        kind = "manual_entry"
    else:
        kind = "extracted"

    def pick(name: str) -> str | None:
        if record is not None:  # the user's corrections win over the AI reading
            return record.corrected_json.get(name)
        if extraction is not None and extraction.validated_json:
            return (extraction.validated_json.get(name) or {}).get("value")
        return None

    return DocumentSummary(
        id=doc.id,
        created_at=as_utc(doc.created_at),
        saved=record is not None,
        kind=kind,
        full_name=pick("full_name"),
        licence_number=pick("licence_number"),
        date_of_expiry=pick("date_of_expiry"),
        expires_at=as_utc(doc.expires_at),
        parent_id=doc.parent_id,
        image_url=f"/api/documents/{doc.id}/image",
    )
