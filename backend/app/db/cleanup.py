"""Deleting documents, and expiring the ones the user never saved.

Retention rule (kept deliberately simple): a document expires `unsaved_ttl_hours` after
upload unless the user saves it, which clears `expires_at`. Saved documents live until the
user deletes them. There is no scheduler: purging runs on startup and on each upload.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document
from app.storage.image_store import ImageStore

logger = logging.getLogger(__name__)


def delete_document(db: Session, store: ImageStore, doc: Document) -> None:
    """Remove the image file and every row for this document (children cascade)."""
    store.delete(doc.image_key)
    db.delete(doc)
    db.commit()


def purge_expired(db: Session, store: ImageStore, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    expired = db.scalars(
        select(Document).where(Document.expires_at.is_not(None), Document.expires_at <= now)
    ).all()
    for doc in expired:
        store.delete(doc.image_key)
        db.delete(doc)
    db.commit()
    if expired:
        logger.info("Purged %d expired document(s)", len(expired))  # count only, no PII
    return len(expired)
