"""Bring an existing database up to date.

`create_all` only creates *missing tables*; it never adds a column or index to a table that already
exists. Older databases therefore need explicit steps. There is no migration framework on purpose:
this app has one table-shape change so far, and SQLite makes it three statements.
"""

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Document
from app.services.validation import licence_key


def migrate(engine: Engine) -> None:
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(documents)")}
        if "licence_key" not in columns:
            conn.exec_driver_sql("ALTER TABLE documents ADD COLUMN licence_key VARCHAR(64)")

    # Must come before the unique index: an index cannot be built over duplicate keys.
    with Session(engine) as db:
        _backfill_licence_keys(db)

    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_session_licence "
            "ON documents (session_id, licence_key)"
        )


def _backfill_licence_keys(db: Session) -> None:
    """Give existing documents their key, without ever deleting anything.

    Where a database already holds duplicates (made before this rule existed) one document per
    licence gets the key: the saved one if there is one, otherwise the oldest. The others keep no
    key, so they stay visible and the user can delete them, but they no longer block anything.
    """
    taken = {
        (d.session_id, d.licence_key)
        for d in db.scalars(select(Document).where(Document.licence_key.is_not(None)))
    }
    rows = db.scalars(
        select(Document)
        .where(Document.licence_key.is_(None))
        .options(selectinload(Document.extractions), selectinload(Document.record))
    ).all()
    # Filtered here, not in SQL: SQLAlchemy stores a Python None in a JSON column as the JSON value
    # `null`, which `IS NULL` does not match. (A multi-licence image has no licence number to key.)
    pending = [d for d in rows if not d.candidates_json]
    pending.sort(key=lambda d: (d.record is None, d.created_at))  # saved first, then oldest

    for doc in pending:
        key = licence_key(_number_of(doc))
        if key and (doc.session_id, key) not in taken:
            doc.licence_key = key
            taken.add((doc.session_id, key))
    db.commit()


def _number_of(doc: Document) -> str | None:
    if doc.record is not None:  # what the user saved wins over what the AI read
        return doc.record.corrected_json.get("licence_number")
    extraction = max(doc.extractions, key=lambda e: e.id, default=None)
    if extraction is None or extraction.model == "none" or not extraction.validated_json:
        return None
    return (extraction.validated_json.get("licence_number") or {}).get("value")
