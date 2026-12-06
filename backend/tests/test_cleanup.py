from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.cleanup import delete_document, purge_expired
from app.db.models import ChatMessage, Document, Extraction, Record
from app.storage.image_store import LocalDiskStore

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def add_document(
    db: Session, store: LocalDiskStore, *, expires_at: datetime | None, doc_id: str
) -> Document:
    key = store.save(b"img", "png")
    doc = Document(
        id=doc_id,
        session_id="s1",
        image_key=key,
        sha256="0" * 64,
        mime="image/png",
        width=10,
        height=10,
        expires_at=expires_at,
    )
    doc.extractions.append(Extraction(model="m", prompt_version="v1"))
    doc.messages.append(ChatMessage(role="user", content="hi"))
    doc.record = Record(extracted_json={}, corrected_json={}, diff_json={})
    db.add(doc)
    db.commit()
    return doc


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_expired_unsaved_documents_are_purged_with_files_and_children(db, store):
    expired = add_document(db, store, expires_at=NOW - timedelta(hours=1), doc_id="a" * 32)
    key = expired.image_key

    assert purge_expired(db, store, now=NOW) == 1

    assert count(db, Document) == 0
    assert count(db, Extraction) == count(db, ChatMessage) == count(db, Record) == 0
    with pytest.raises(FileNotFoundError):
        store.read(key)


def test_unexpired_and_saved_documents_are_kept(db, store):
    add_document(db, store, expires_at=NOW + timedelta(hours=1), doc_id="b" * 32)
    add_document(db, store, expires_at=None, doc_id="c" * 32)  # saved: never expires

    assert purge_expired(db, store, now=NOW) == 0
    assert count(db, Document) == 2


def test_explicit_delete_removes_saved_documents_too(db, store):
    doc = add_document(db, store, expires_at=None, doc_id="d" * 32)
    key = doc.image_key

    delete_document(db, store, doc)

    assert count(db, Document) == 0
    assert count(db, Record) == 0
    with pytest.raises(FileNotFoundError):
        store.read(key)
