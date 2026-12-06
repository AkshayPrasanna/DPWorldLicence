"""HTTP API tests with a fake LLM and fake OCR (fast, no network, no tesseract needed)."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.errors import AppError, ErrorCode
from app.main import create_app
from tests.conftest import make_image_bytes, unique_image
from tests.fake_llm import FakeLlm, multiple, not_a_licence, single
from tests.fixtures import numbered_reads, sample1_read, sample2_read


def no_ocr(_: bytes):
    return []


def client_for(settings, llm=None, **overrides) -> TestClient:
    if overrides:
        settings = settings.model_copy(update=overrides)
    return TestClient(create_app(settings, llm=llm, ocr_fn=no_ocr))


@pytest.fixture
def make_client(settings):
    clients: list[TestClient] = []

    def factory(llm=None, **overrides) -> TestClient:
        c = client_for(settings, llm, **overrides)
        c.__enter__()
        clients.append(c)
        return c

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


def upload(client: TestClient, data: bytes | None = None, name="licence.jpg", ctype="image/jpeg"):
    return client.post("/api/documents", files={"file": (name, data or unique_image(), ctype)})


def good_values(**overrides) -> dict:
    values = {
        "full_name": "ROHAN ANIL DESHMUKH",
        "licence_number": "MH12 20190001234",
        "date_of_birth": "1990-08-12",
        "date_of_issue": "2019-06-16",
        "date_of_expiry": "2034-06-15",
        "vehicle_classes": [{"code": "LMV"}],
    }
    return {**values, **overrides}


# ---- upload ------------------------------------------------------------------------------------


def test_upload_extracts_and_sets_a_session_cookie(make_client):
    client = make_client(FakeLlm(single(sample1_read())))

    response = upload(client)

    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "extracted"
    assert body["extraction"]["licence"]["full_name"]["value"] == "ROHAN ANIL DESHMUKH"
    assert body["extraction"]["licence"]["date_of_expiry"]["value"] == "2034-06-15"
    assert body["document"]["saved"] is False
    assert body["document"]["image_url"] == f"/api/documents/{body['document']['id']}/image"
    cookie = response.headers["set-cookie"]
    assert "sid=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie


def test_stored_image_is_the_normalised_copy(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    doc = upload(client, make_image_bytes("JPEG", size=(300, 100))).json()["document"]

    image = client.get(doc["image_url"])

    assert image.status_code == 200
    assert image.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(image.content)).size == (300, 100)
    assert image.headers["cache-control"].startswith("private")


@pytest.mark.parametrize(
    ("data", "name", "status", "code"),
    [
        (b"not an image", "evil.png", 415, "UNSUPPORTED_TYPE"),
        (b"", "empty.png", 422, "IMAGE_UNREADABLE"),
        (make_image_bytes("GIF"), "x.gif", 415, "UNSUPPORTED_TYPE"),
    ],
)
def test_bad_uploads_are_rejected_with_a_typed_error(make_client, data, name, status, code):
    client = make_client(FakeLlm())
    response = client.post("/api/documents", files={"file": (name, data, "image/png")})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_oversized_upload_is_rejected(make_client):
    client = make_client(FakeLlm(), max_upload_bytes=1000)
    big = make_image_bytes("PNG", size=(200, 200))
    assert len(big) > 1000
    response = upload(client, big, "big.png", "image/png")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_declared_huge_body_is_refused_before_reading_it(make_client):
    client = make_client(FakeLlm(), max_upload_bytes=1000)
    response = client.post(
        "/api/documents",
        content=b"x",
        headers={"content-length": str(10_000_000), "content-type": "multipart/form-data"},
    )
    assert response.status_code == 413


def test_non_licence_image_is_rejected_and_nothing_is_stored(make_client, settings):
    client = make_client(FakeLlm(not_a_licence()))

    response = upload(client)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NOT_A_LICENCE"
    assert list(settings.uploads_dir.iterdir()) == []
    assert client.get("/api/documents").json() == []


def test_multiple_licences_return_candidates_for_picking(make_client):
    client = make_client(FakeLlm(multiple([20, 5, 845, 515], [20, 515, 850, 995])))

    body = upload(client).json()

    assert body["outcome"] == "multiple_licences"
    assert body["extraction"] is None
    assert len(body["candidates"]) == 2
    assert 0 <= body["candidates"][0]["x0"] < body["candidates"][1]["x0"] <= 1


def test_selecting_a_licence_crops_it_and_reads_it_as_a_child_document(make_client):
    llm = FakeLlm(multiple([20, 5, 845, 515], [20, 515, 850, 995]), single(sample2_read()))
    client = make_client(llm)
    parent = upload(
        client, make_image_bytes("PNG", size=(800, 400)), "both.png", "image/png"
    ).json()

    chosen = client.post(f"/api/documents/{parent['document']['id']}/select", json={"index": 1})

    assert chosen.status_code == 200
    body = chosen.json()
    assert body["outcome"] == "extracted"
    assert body["extraction"]["licence"]["full_name"]["value"] == "PRIYA SHARMA"
    assert body["document"]["parent_id"] == parent["document"]["id"]
    assert body["document"]["id"] != parent["document"]["id"]
    assert "already been cropped" in llm.calls[1].prompt
    child_image = Image.open(io.BytesIO(client.get(body["document"]["image_url"]).content))
    assert child_image.width < 800  # it really is a crop


def test_select_validates_the_index_and_the_document(make_client):
    client = make_client(
        FakeLlm(single(sample1_read()), multiple([0, 0, 900, 480], [0, 520, 900, 990]))
    )
    plain = upload(client).json()["document"]["id"]
    assert client.post(f"/api/documents/{plain}/select", json={"index": 0}).status_code == 422

    parent = upload(client, make_image_bytes("PNG", size=(600, 300)), "x.png", "image/png").json()
    pid = parent["document"]["id"]
    assert client.post(f"/api/documents/{pid}/select", json={"index": 5}).status_code == 422
    assert client.post(f"/api/documents/{pid}/select", json={"index": -1}).status_code == 422


# ---- graceful degradation ----------------------------------------------------------------------


def test_without_an_api_key_the_user_gets_a_blank_form(make_client):
    client = make_client(llm=None)  # no key configured

    response = upload(client)

    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "manual_entry"
    assert "manually" in body["notice"]
    assert body["extraction"]["licence"]["full_name"]["status"] == "missing"
    assert client.get(body["document"]["image_url"]).status_code == 200


@pytest.mark.parametrize(
    "code",
    [
        ErrorCode.LLM_TIMEOUT,
        ErrorCode.LLM_RATE_LIMITED,
        ErrorCode.LLM_BAD_OUTPUT,
        ErrorCode.LLM_UNAVAILABLE,
    ],
)
def test_model_failures_degrade_to_manual_entry_not_an_error_page(make_client, code):
    client = make_client(FakeLlm(AppError(code, "The AI had a problem.")))

    body = upload(client).json()

    assert body["outcome"] == "manual_entry"
    assert body["notice"].startswith("The AI had a problem.")


def test_unexpected_pipeline_errors_are_not_swallowed(make_client):
    client = make_client(FakeLlm(AppError(ErrorCode.IMAGE_UNREADABLE, "bad")))
    assert upload(client).status_code == 422


# ---- isolation ---------------------------------------------------------------------------------


def test_documents_are_private_to_their_session(make_client, settings):
    alice = make_client(FakeLlm(single(sample1_read())))
    doc = upload(alice).json()["document"]

    bob = TestClient(alice.app)  # a different browser: no cookie
    with bob:
        for method, url in [
            ("get", f"/api/documents/{doc['id']}"),
            ("get", doc["image_url"]),
            ("delete", f"/api/documents/{doc['id']}"),
        ]:
            response = getattr(bob, method)(url)
            assert response.status_code == 404, (method, url)
            assert response.json()["error"]["code"] == "NOT_FOUND"
        saved = bob.put(f"/api/documents/{doc['id']}/record", json={"values": good_values()})
        assert saved.status_code == 404

    assert alice.get(f"/api/documents/{doc['id']}").status_code == 200  # still Alice's


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "x" * 32, "A" * 32, "0" * 31, "%2e%2e"])
def test_malformed_ids_are_a_plain_404(make_client, bad_id):
    client = make_client(FakeLlm())
    assert client.get(f"/api/documents/{bad_id}").status_code == 404


def test_a_forged_cookie_cannot_reach_another_sessions_document(make_client):
    alice = make_client(FakeLlm(single(sample1_read())))
    doc = upload(alice).json()["document"]

    mallory = TestClient(alice.app, cookies={"sid": "0" * 32})
    with mallory:
        assert mallory.get(f"/api/documents/{doc['id']}").status_code == 404


def test_malformed_session_cookie_is_replaced(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    client.cookies.set("sid", "not-a-valid-session")
    response = upload(client)
    assert response.status_code == 200
    assert "sid=" in response.headers["set-cookie"]


# ---- limits ------------------------------------------------------------------------------------


def test_upload_rate_limit_applies_per_session(make_client):
    client = make_client(FakeLlm(*map(single, numbered_reads(5))), upload_limit_per_min=2)

    statuses = [upload(client).status_code for _ in range(3)]

    assert statuses == [200, 200, 429]
    error = upload(client).json()["error"]
    assert error["code"] == "RATE_LIMITED" and "try again" in error["message"]


def test_daily_llm_budget_degrades_to_manual_entry(make_client):
    client = make_client(FakeLlm(*map(single, numbered_reads(5))), daily_llm_call_cap=1)

    assert upload(client).json()["outcome"] == "extracted"
    second = upload(client).json()
    assert second["outcome"] == "manual_entry"
    assert "daily limit" in second["notice"]


# ---- delete & expiry ---------------------------------------------------------------------------


def test_delete_removes_document_and_image(make_client, settings):
    client = make_client(FakeLlm(single(sample1_read())))
    doc = upload(client).json()["document"]
    assert len(list(settings.uploads_dir.iterdir())) == 1

    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204

    assert client.get(f"/api/documents/{doc['id']}").status_code == 404
    assert list(settings.uploads_dir.iterdir()) == []


def test_expired_unsaved_documents_are_purged_on_the_next_upload(make_client, settings):
    client = make_client(
        FakeLlm(single(sample1_read()), single(sample2_read())), unsaved_ttl_hours=0
    )
    first = upload(client).json()["document"]["id"]

    upload(client)  # purge runs before this one is stored

    assert client.get(f"/api/documents/{first}").status_code == 404
