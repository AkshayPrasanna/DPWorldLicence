from sqlalchemy import select

from app.core.errors import AppError, ErrorCode
from app.db.models import Document, LibraryEntry, Record
from app.services.library.index import load_items, sync_index
from tests.fake_embedder import FakeEmbedder
from tests.library_helpers import add_saved, values


def entries_of(db, sid):
    return {e.document_id: e for e in db.scalars(select(LibraryEntry).filter_by(session_id=sid))}


def test_load_items_returns_only_this_sessions_saved_licences(db):
    mine = add_saved(db, "alice", values("ASHA RAO", "N1"))
    add_saved(db, "bob", values("BILAL KHAN", "N2"))

    items = load_items(db, "alice")

    assert [i.document_id for i in items] == [mine]
    assert "Holder: ASHA RAO" in items[0].text and "Vehicle class: LMV" in items[0].text


def test_unsaved_documents_are_not_searchable(db):
    saved = add_saved(db, "alice", values("ASHA RAO", "N1"))
    draft = add_saved(db, "alice", values("DRAFT PERSON", "N9"))
    db.delete(db.get(Record, draft))
    db.commit()

    assert [i.document_id for i in load_items(db, "alice")] == [saved]


def test_first_sync_embeds_everything_in_one_batch(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))
    add_saved(db, "alice", values("BILAL KHAN", "N2"))
    embedder = FakeEmbedder()

    entries = sync_index(db, "alice", load_items(db, "alice"), embedder)

    assert len(entries) == 2 and len(embedder.document_batches) == 1
    assert all(e.embedding and e.embedding_model == embedder.model_id for e in entries.values())


def test_a_second_sync_embeds_nothing(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))
    embedder = FakeEmbedder()
    sync_index(db, "alice", load_items(db, "alice"), embedder)

    sync_index(db, "alice", load_items(db, "alice"), embedder)

    assert len(embedder.document_batches) == 1


def test_editing_a_saved_licence_re_embeds_only_that_one(db):
    edited = add_saved(db, "alice", values("ASHA RAO", "N1"))
    add_saved(db, "alice", values("BILAL KHAN", "N2"))
    embedder = FakeEmbedder()
    sync_index(db, "alice", load_items(db, "alice"), embedder)

    record = db.get(Record, edited)
    record.corrected_json = values("ASHA RAO", "N1", blood="B+").model_dump()
    db.commit()
    entries = sync_index(db, "alice", load_items(db, "alice"), embedder)

    assert len(embedder.document_batches) == 2 and len(embedder.document_batches[1]) == 1
    assert "Blood group: B+" in entries[edited].text


def test_a_licence_removed_from_the_library_leaves_the_index(db):
    keep = add_saved(db, "alice", values("ASHA RAO", "N1"))
    drop = add_saved(db, "alice", values("BILAL KHAN", "N2"))
    sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder())

    db.delete(db.get(Document, drop))  # the database cascades to the index entry
    db.commit()

    assert set(entries_of(db, "alice")) == {keep}


def test_stale_entries_are_pruned_on_sync(db):
    keep = add_saved(db, "alice", values("ASHA RAO", "N1"))
    gone = add_saved(db, "alice", values("BILAL KHAN", "N2"))
    sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder())
    db.delete(db.get(Record, gone))  # still a document, no longer a saved licence
    db.commit()

    entries = sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder())

    assert set(entries) == {keep} and set(entries_of(db, "alice")) == {keep}


def test_the_index_is_per_session(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))
    bobs = add_saved(db, "bob", values("BILAL KHAN", "N2"))

    sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder())

    assert entries_of(db, "bob") == {}
    assert set(sync_index(db, "bob", load_items(db, "bob"), None)) == {bobs}


def test_embedding_failure_leaves_licences_keyword_searchable_and_retries_later(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))

    entries = sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder(fail=True))
    assert len(entries) == 1 and all(e.embedding is None for e in entries.values())

    healthy = FakeEmbedder()
    entries = sync_index(db, "alice", load_items(db, "alice"), healthy)
    assert all(e.embedding for e in entries.values()) and len(healthy.document_batches) == 1


def test_changing_the_embedding_model_re_embeds(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))
    sync_index(db, "alice", load_items(db, "alice"), FakeEmbedder())

    class NewModel(FakeEmbedder):
        model_id = "fake-embed-v2@64"

    newer = NewModel()
    entries = sync_index(db, "alice", load_items(db, "alice"), newer)

    assert len(newer.document_batches) == 1
    assert {e.embedding_model for e in entries.values()} == {"fake-embed-v2@64"}


def test_without_an_embedder_entries_are_text_only(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))
    entries = sync_index(db, "alice", load_items(db, "alice"), None)
    assert [e.embedding for e in entries.values()] == [None]


def test_unexpected_errors_are_not_swallowed(db):
    add_saved(db, "alice", values("ASHA RAO", "N1"))

    class Boom(FakeEmbedder):
        def embed_documents(self, texts):
            raise RuntimeError("bug")

    try:
        sync_index(db, "alice", load_items(db, "alice"), Boom())
    except RuntimeError:
        return
    raise AssertionError("a programming error must not be hidden as 'embeddings are down'")


def test_app_errors_are_typed():
    assert AppError(ErrorCode.LLM_UNAVAILABLE, "x").code is ErrorCode.LLM_UNAVAILABLE
