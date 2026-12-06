"""The licence list: everything this session uploaded, drafts and saved, newest first."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import unique_image
from tests.fake_llm import FakeLlm, multiple, single
from tests.fixtures import sample1_read, sample2_read


@pytest.fixture
def make_client(settings):
    clients: list[TestClient] = []

    def factory(llm, **overrides) -> TestClient:
        s = settings.model_copy(update=overrides) if overrides else settings
        client = TestClient(create_app(s, llm=llm, ocr_fn=lambda _: []))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


def upload(client: TestClient) -> dict:
    files = {"file": ("l.png", unique_image("PNG"), "image/png")}
    return client.post("/api/documents", files=files).json()


def save_name(client: TestClient, state: dict, name: str) -> None:
    licence = state["extraction"]["licence"]
    values = {
        "full_name": name,
        "licence_number": licence["licence_number"]["value"],
        "date_of_birth": licence["date_of_birth"]["value"],
        "date_of_issue": licence["date_of_issue"]["value"],
        "date_of_expiry": licence["date_of_expiry"]["value"],
        "vehicle_classes": [{"code": "LMV"}],
    }
    response = client.put(
        f"/api/documents/{state['document']['id']}/record",
        json={"values": values, "acknowledged_warnings": True},
    )
    assert response.status_code == 200, response.text


def listing(client: TestClient) -> list[dict]:
    return client.get("/api/documents").json()


def test_an_empty_session_has_an_empty_list(make_client):
    assert listing(make_client(FakeLlm())) == []


def test_drafts_and_saved_licences_are_listed_newest_first_with_their_names(make_client):
    client = make_client(FakeLlm(single(sample1_read()), single(sample2_read())))
    first, second = upload(client), upload(client)
    save_name(client, first, "ROHAN, CORRECTED")

    rows = listing(client)

    assert [r["id"] for r in rows] == [second["document"]["id"], first["document"]["id"]]
    draft, saved = rows
    assert (draft["saved"], draft["kind"], draft["full_name"]) == (
        False,
        "extracted",
        "PRIYA SHARMA",
    )
    assert draft["licence_number"] == "DL-0420110005678"
    assert draft["date_of_expiry"] == "2038-04-09"
    assert draft["expires_at"] is not None  # a draft says when it will be removed
    assert (saved["saved"], saved["full_name"]) == (True, "ROHAN, CORRECTED")  # corrections win
    assert saved["expires_at"] is None  # saved means kept
    assert saved["image_url"] == f"/api/documents/{saved['id']}/image"


def test_a_blank_manual_entry_form_is_listed_as_such(make_client):
    client = make_client(llm=None)
    upload(client)

    [row] = listing(client)

    assert row["kind"] == "manual_entry"
    assert row["full_name"] is None and row["licence_number"] is None


def test_a_multi_licence_image_is_listed_only_until_a_licence_is_picked(make_client):
    boxes = ([20, 5, 845, 515], [20, 515, 850, 995])
    client = make_client(FakeLlm(multiple(*boxes), single(sample1_read()), single(sample2_read())))
    parent = upload(client)["document"]["id"]

    [row] = listing(client)
    assert (row["id"], row["kind"]) == (parent, "needs_selection")

    child_one = client.post(f"/api/documents/{parent}/select", json={"index": 0}).json()
    child_two = client.post(f"/api/documents/{parent}/select", json={"index": 1}).json()

    ids = {r["id"] for r in listing(client)}
    assert ids == {child_one["document"]["id"], child_two["document"]["id"]}  # source is hidden
    assert all(r["parent_id"] == parent for r in listing(client))

    for child in (child_one, child_two):  # remove every licence picked from it...
        client.delete(f"/api/documents/{child['document']['id']}")
    [row] = listing(client)  # ...and the source image is offered for picking again
    assert (row["id"], row["kind"]) == (parent, "needs_selection")


def test_deleting_removes_the_row(make_client):
    client = make_client(FakeLlm(single(sample1_read()), single(sample2_read())))
    keep, drop = upload(client), upload(client)

    client.delete(f"/api/documents/{drop['document']['id']}")

    assert [r["id"] for r in listing(client)] == [keep["document"]["id"]]


def test_each_browser_sees_only_its_own_licences(make_client):
    alice = make_client(FakeLlm(single(sample1_read())))
    upload(alice)

    bob = TestClient(alice.app)
    with bob:
        assert bob.get("/api/documents").json() == []
    assert len(listing(alice)) == 1


def test_timestamps_are_explicitly_utc_so_browsers_do_not_read_them_as_local_time(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    save_name(client, state, "ROHAN")
    doc_id = state["document"]["id"]

    # Read back through fresh requests: SQLite hands datetimes back without a timezone.
    [row] = listing(client)
    detail = client.get(f"/api/documents/{doc_id}").json()

    for stamp in (row["created_at"], detail["document"]["created_at"], detail["saved_at"]):
        assert datetime.fromisoformat(stamp).utcoffset().total_seconds() == 0
        assert stamp.endswith(("Z", "+00:00"))
