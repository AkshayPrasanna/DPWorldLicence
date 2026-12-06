"""One licence number per person: the same licence cannot be added again and again."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError, ErrorCode
from app.db.models import Document
from app.main import create_app
from app.services import documents as docs_service
from tests.conftest import unique_image
from tests.fake_llm import FakeLlm, multiple, single
from tests.fixtures import sample1_read, sample2_read, with_number

PNG = "image/png"


@pytest.fixture
def make_client(settings):
    clients: list[TestClient] = []

    def factory(llm) -> TestClient:
        client = TestClient(create_app(settings, llm=llm, ocr_fn=lambda _: []))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


def upload(client: TestClient, data: bytes | None = None):
    return client.post(
        "/api/documents", files={"file": ("l.png", data or unique_image("PNG"), PNG)}
    )


def save(client: TestClient, doc_id: str, number: str | None, name: str = "SOMEONE"):
    values = {
        "full_name": name,
        "licence_number": number,
        "date_of_birth": "1990-08-12",
        "date_of_issue": "2019-06-16",
        "date_of_expiry": "2034-06-15",
        "vehicle_classes": [{"code": "LMV"}],
    }
    return client.put(
        f"/api/documents/{doc_id}/record", json={"values": values, "acknowledged_warnings": True}
    )


def listing(client: TestClient) -> list[dict]:
    return client.get("/api/documents").json()


def error_of(response) -> dict:
    return response.json()["error"]


# ---- the same image ----------------------------------------------------------------------------


def test_the_same_image_again_is_refused_without_spending_a_model_call(make_client):
    llm = FakeLlm(single(sample1_read()))
    client = make_client(llm)
    data = unique_image("PNG")
    first = upload(client, data).json()["document"]["id"]

    again = upload(client, data)

    assert again.status_code == 409
    assert error_of(again)["code"] == "DUPLICATE_IMAGE"
    assert error_of(again)["existing_id"] == first
    assert len(llm.calls) == 1  # no second model call
    assert len(listing(client)) == 1


def test_a_failed_read_does_not_block_retrying_the_same_file(make_client):
    llm = FakeLlm(AppError(ErrorCode.LLM_TIMEOUT, "Too slow."), single(sample1_read()))
    client = make_client(llm)
    data = unique_image("PNG")

    first = upload(client, data).json()
    retry = upload(client, data)

    assert first["outcome"] == "manual_entry"  # reading failed: a blank form, nothing to protect
    assert retry.status_code == 200 and retry.json()["outcome"] == "extracted"


# ---- the same licence, a different photo -------------------------------------------------------


def test_another_photo_of_a_licence_already_listed_is_refused_by_number(make_client, settings):
    client = make_client(FakeLlm(single(sample1_read()), single(sample1_read())))
    first = upload(client).json()["document"]["id"]

    second = upload(client)  # a different image, but the same licence

    assert second.status_code == 409
    err = error_of(second)
    assert err["code"] == "DUPLICATE_LICENCE"
    assert err["existing_id"] == first
    assert "MH12 20190001234" in err["message"]
    assert len(listing(client)) == 1
    assert len(list(settings.uploads_dir.iterdir())) == 1  # the refused image was not kept


@pytest.mark.parametrize("variant", ["mh12 20190001234", "MH12-2019-0001234", " MH1220190001234 "])
def test_matching_ignores_spacing_punctuation_and_case(make_client, variant):
    client = make_client(
        FakeLlm(single(sample1_read()), single(with_number(sample1_read(), variant)))
    )
    upload(client)
    assert error_of(upload(client))["code"] == "DUPLICATE_LICENCE"


def test_different_numbers_are_different_licences(make_client):
    client = make_client(FakeLlm(single(sample1_read()), single(sample2_read())))
    assert upload(client).status_code == 200
    assert upload(client).status_code == 200
    assert len(listing(client)) == 2


def test_each_browser_has_its_own_list_so_the_same_licence_can_be_added_in_each(make_client):
    alice = make_client(FakeLlm(single(sample1_read()), single(sample1_read())))
    assert upload(alice).status_code == 200

    bob = TestClient(alice.app)
    with bob:
        assert upload(bob).status_code == 200  # another person's list is none of Alice's business
    assert len(listing(alice)) == 1


def test_deleting_a_licence_lets_it_be_added_again(make_client):
    client = make_client(FakeLlm(single(sample1_read()), single(sample1_read())))
    first = upload(client).json()["document"]["id"]
    client.delete(f"/api/documents/{first}")

    assert upload(client).status_code == 200


# ---- editing the number ------------------------------------------------------------------------


def test_saving_with_a_number_that_belongs_to_another_licence_is_refused(make_client):
    client = make_client(FakeLlm(single(sample1_read()), single(sample2_read())))
    a = upload(client).json()["document"]["id"]
    b = upload(client).json()["document"]["id"]

    response = save(client, b, "MH12 20190001234")  # A's number

    assert response.status_code == 409
    assert error_of(response)["code"] == "DUPLICATE_LICENCE"
    assert error_of(response)["existing_id"] == a
    assert client.get(f"/api/documents/{b}").json()["document"]["saved"] is False


def test_resaving_a_licence_with_its_own_number_is_fine(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    a = upload(client).json()["document"]["id"]
    assert save(client, a, "MH12 20190001234").status_code == 200
    assert save(client, a, "MH12 20190001234", name="CORRECTED").status_code == 200


def test_changing_a_number_frees_the_old_one_and_claims_the_new_one(make_client):
    client = make_client(
        FakeLlm(single(sample1_read()), single(sample1_read()), single(sample2_read()))
    )
    a = upload(client).json()["document"]["id"]
    assert save(client, a, "MH12 20199999999").status_code == 200  # the AI misread it; corrected

    # The original number is free again, so the real licence can now be uploaded...
    second = upload(client)
    assert second.status_code == 200
    # ...and the corrected number is now taken.
    other = upload(client).json()["document"]["id"]
    assert error_of(save(client, other, "mh12 2019 9999999"))["code"] == "DUPLICATE_LICENCE"


def test_documents_without_a_number_never_collide(make_client):
    client = make_client(llm=None)  # no model: blank forms
    a, b = (upload(client).json()["document"]["id"] for _ in range(2))

    assert save(client, a, None, "ONE").status_code == 200
    assert save(client, b, None, "TWO").status_code == 200


# ---- licences picked from a multi-licence image -----------------------------------------------

BOXES = ([20, 5, 845, 515], [20, 515, 850, 995])


def test_picking_a_licence_that_is_already_listed_is_refused(make_client):
    client = make_client(FakeLlm(single(sample1_read()), multiple(*BOXES), single(sample1_read())))
    existing = upload(client).json()["document"]["id"]
    parent = upload(client).json()["document"]["id"]

    response = client.post(f"/api/documents/{parent}/select", json={"index": 0})

    assert response.status_code == 409
    assert error_of(response)["code"] == "DUPLICATE_LICENCE"
    assert error_of(response)["existing_id"] == existing
    assert [r["kind"] for r in listing(client)] == ["needs_selection", "extracted"]  # no child made


def test_picking_the_same_licence_twice_opens_the_first_one(make_client):
    llm = FakeLlm(multiple(*BOXES), single(sample2_read()))
    client = make_client(llm)
    parent = upload(client).json()["document"]["id"]
    child = client.post(f"/api/documents/{parent}/select", json={"index": 1}).json()["document"][
        "id"
    ]

    again = client.post(f"/api/documents/{parent}/select", json={"index": 1})

    assert again.status_code == 409
    assert error_of(again)["code"] == "DUPLICATE_IMAGE"
    assert error_of(again)["existing_id"] == child
    assert len(llm.calls) == 2  # the upload and the first pick; the repeat cost nothing


# ---- the database is the last line of defence --------------------------------------------------


def test_the_database_itself_refuses_two_documents_with_the_same_number(db):
    def doc(doc_id: str, session: str, key: str | None) -> Document:
        return Document(
            id=doc_id,
            session_id=session,
            image_key=f"{doc_id}.png",
            sha256=doc_id,
            mime="image/png",
            width=1,
            height=1,
            licence_key=key,
        )

    db.add_all([doc("a" * 32, "s1", "MH1220190001234"), doc("b" * 32, "s2", "MH1220190001234")])
    db.commit()  # same number in a different session is fine
    db.add_all([doc("c" * 32, "s1", None), doc("d" * 32, "s1", None)])
    db.commit()  # no number: never collides

    db.add(doc("e" * 32, "s1", "MH1220190001234"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_a_race_between_two_uploads_is_settled_by_the_unique_index(
    make_client, settings, monkeypatch
):
    client = make_client(FakeLlm(single(sample1_read()), single(sample1_read())))
    first = upload(client).json()["document"]["id"]

    # Simulate the other upload landing between our check and our insert: the check sees nothing.
    real = docs_service.find_by_licence_key
    calls = {"n": 0}

    def blind_once(*args, **kwargs):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(*args, **kwargs)

    monkeypatch.setattr(docs_service, "find_by_licence_key", blind_once)

    response = upload(client)

    assert response.status_code == 409
    assert error_of(response)["code"] == "DUPLICATE_LICENCE"
    assert error_of(response)["existing_id"] == first  # found after the insert was refused
    assert len(listing(client)) == 1
    assert len(list(settings.uploads_dir.iterdir())) == 1  # and the orphaned image was removed
