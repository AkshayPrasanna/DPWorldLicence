"""Keep the search index in step with the saved licences.

Indexing is lazy and idempotent: before answering, we compare each saved licence's text with its
index entry and only embed what is new or changed. That keeps the save flow completely unaware of
search (saving, editing and deleting licences behave exactly as before), and makes the index
self-healing: if embedding failed once, the next question simply tries again.
"""

import hashlib
import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Document, LibraryEntry, Record, utcnow
from app.schemas.licence import LicenceValues
from app.services.library.embeddings import Embedder
from app.services.library.text import licence_text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LibraryItem:
    """One saved licence: its identity, its saved values, and the text that represents it."""

    document_id: str
    values: LicenceValues
    text: str


def load_items(db: Session, session_id: str) -> list[LibraryItem]:
    """The user's saved licences (corrected values, not the raw AI reading), newest first."""
    rows = db.execute(
        select(Document.id, Record.corrected_json)
        .join(Record, Record.document_id == Document.id)
        .where(Document.session_id == session_id)
        .order_by(Record.saved_at.desc())
    ).all()
    items = []
    for doc_id, corrected in rows:
        values = LicenceValues.model_validate(corrected)
        items.append(LibraryItem(doc_id, values, licence_text(values)))
    return items


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def sync_index(
    db: Session, session_id: str, items: list[LibraryItem], embedder: Embedder | None
) -> dict[str, LibraryEntry]:
    """Bring this session's index entries up to date and return them keyed by document id.

    Never raises for an embedding failure: those licences stay keyword-searchable, and are
    embedded on a later question.
    """
    entries = {
        e.document_id: e
        for e in db.scalars(select(LibraryEntry).where(LibraryEntry.session_id == session_id))
    }
    wanted = {item.document_id for item in items}
    for doc_id in [d for d in entries if d not in wanted]:
        db.delete(entries.pop(doc_id))

    stale: list[LibraryEntry] = []
    for item in items:
        digest = _hash(item.text)
        entry = entries.get(item.document_id)
        if entry is None:
            entry = LibraryEntry(
                document_id=item.document_id,
                session_id=session_id,
                text=item.text,
                content_hash=digest,
            )
            db.add(entry)
            entries[item.document_id] = entry
        elif entry.content_hash != digest:
            entry.text, entry.content_hash = item.text, digest
            entry.embedding = entry.embedding_model = None
            entry.updated_at = utcnow()
        if embedder is not None and (
            entry.embedding is None or entry.embedding_model != embedder.model_id
        ):
            stale.append(entry)

    if embedder is not None and stale:
        try:
            vectors = embedder.embed_documents([e.text for e in stale])
        except AppError as exc:
            logger.warning("Could not embed %d licence(s): %s", len(stale), exc.code.value)
        else:
            for entry, vector in zip(stale, vectors, strict=True):
                entry.embedding, entry.embedding_model = vector, embedder.model_id

    try:
        db.commit()
    except IntegrityError:
        # A concurrent question indexed the same licence first. Theirs is as good as ours.
        db.rollback()
        entries = {
            e.document_id: e
            for e in db.scalars(select(LibraryEntry).where(LibraryEntry.session_id == session_id))
        }
    return entries
