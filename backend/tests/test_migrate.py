"""An existing database (made before the unique-licence rule) is upgraded without losing anything."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.migrate import migrate
from app.db.models import Base, Document, Extraction, Record
from app.db.session import init_db, make_engine

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def make_doc(
    doc_id: str,
    session: str,
    minutes: int,
    number: str | None,
    *,
    saved: str | None = None,
    blank: bool = False,
    picker: bool = False,
) -> Document:
    doc = Document(
        id=doc_id,
        session_id=session,
        image_key=f"{doc_id}.png",
        sha256=doc_id,
        mime="image/png",
        width=1,
        height=1,
        created_at=T0 + timedelta(minutes=minutes),
        candidates_json=[{"x0": 0, "y0": 0, "x1": 1, "y1": 1}] if picker else None,
    )
    if not picker:
        validated = {"licence_number": {"value": number}} if number else {}
        doc.extractions.append(
            Extraction(model="none" if blank else "m", prompt_version="v", validated_json=validated)
        )
    if saved is not None:
        doc.record = Record(
            extracted_json={}, corrected_json={"licence_number": saved}, diff_json={}
        )
    return doc


@pytest.fixture
def old_engine(tmp_path):
    """A database as the previous version left it: no licence_key column, no unique index."""
    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                make_doc("a" * 32, "S", 1, "MH12 20190001234"),  # oldest draft of licence A
                make_doc("b" * 32, "S", 2, "MH12 20190001234"),  # a later duplicate of A
                make_doc("c" * 32, "S", 3, "DL-0420110005678"),  # licence B, once
                make_doc(
                    "d" * 32, "S", 4, "MH12 20190001234", saved="mh12-2019-0001234"
                ),  # A, saved
                make_doc("e" * 32, "S", 5, None, blank=True),  # blank manual-entry form
                make_doc("f" * 32, "S", 6, None, picker=True),  # a multi-licence image
                make_doc("1" * 32, "T", 7, "MH12 20190001234"),  # same number, another person
            ]
        )
        db.commit()
    with engine.begin() as conn:  # roll the schema back to the old shape
        conn.exec_driver_sql("DROP INDEX uq_documents_session_licence")
        conn.exec_driver_sql("ALTER TABLE documents DROP COLUMN licence_key")
    return engine


def keys(engine) -> dict[str, str | None]:
    with Session(engine) as db:
        return {d.id[0]: d.licence_key for d in db.query(Document)}


def test_upgrade_adds_the_column_backfills_keys_and_builds_the_unique_index(old_engine):
    assert "licence_key" not in {c["name"] for c in inspect(old_engine).get_columns("documents")}

    migrate(old_engine)

    assert "licence_key" in {c["name"] for c in inspect(old_engine).get_columns("documents")}
    k = keys(old_engine)
    assert k["d"] == "MH1220190001234"  # the saved one keeps the number (using the saved spelling)
    assert k["a"] is None and k["b"] is None  # older duplicates are kept, but unkeyed
    assert k["c"] == "DL0420110005678"
    assert k["e"] is None and k["f"] is None  # no number, nothing to key
    assert k["1"] == "MH1220190001234"  # another session is independent
    assert "uq_documents_session_licence" in {
        i["name"] for i in inspect(old_engine).get_indexes("documents")
    }


def test_upgrade_never_deletes_anything(old_engine):
    migrate(old_engine)
    assert len(keys(old_engine)) == 7  # the legacy duplicates are still there to review and delete


def test_without_a_saved_copy_the_oldest_upload_keeps_the_number(old_engine):
    with Session(old_engine) as db:
        db.query(Record).delete()
        db.commit()
    migrate(old_engine)
    k = keys(old_engine)
    assert k["a"] == "MH1220190001234" and k["b"] is None and k["d"] is None


def test_the_rule_is_enforced_after_the_upgrade(old_engine):
    migrate(old_engine)
    with Session(old_engine) as db:
        db.add(make_doc("9" * 32, "S", 9, None))
        db.flush()
        with pytest.raises(IntegrityError):  # "d" already holds this number in session S
            db.execute(
                text("UPDATE documents SET licence_key = 'MH1220190001234' WHERE id = :i"),
                {"i": "9" * 32},
            )


def test_running_it_again_changes_nothing(old_engine):
    migrate(old_engine)
    before = keys(old_engine)
    migrate(old_engine)
    migrate(old_engine)
    assert keys(old_engine) == before


def test_a_fresh_database_gets_the_same_schema_through_init_db(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    init_db(engine)
    init_db(engine)  # and starting the app twice is harmless
    assert "uq_documents_session_licence" in {
        i["name"] for i in inspect(engine).get_indexes("documents")
    }
