"""Save / review-and-edit flow: server-side validation, warning confirmation, AI-vs-user diff."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import unique_image
from tests.fake_llm import FakeLlm, multiple, single
from tests.fixtures import numbered_reads, sample1_read, sample2_read

SCALARS = (
    "full_name",
    "guardian_name",
    "licence_number",
    "date_of_birth",
    "date_of_issue",
    "date_of_expiry",
    "address",
    "issuing_authority",
    "blood_group",
    "restrictions",
)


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
    files = {"file": ("l.jpg", unique_image(), "image/jpeg")}
    return client.post("/api/documents", files=files).json()


def values_from(state: dict) -> dict:
    """The form exactly as the AI pre-filled it (what the UI would submit unedited)."""
    licence = state["extraction"]["licence"]
    values = {name: licence[name]["value"] for name in SCALARS}
    values["vehicle_classes"] = [
        {
            "code": c["code"]["value"],
            "issue_date": c["issue_date"]["value"],
            "valid_till": c["valid_till"]["value"],
            "note": c["note"],
        }
        for c in licence["vehicle_classes"]
    ]
    values["other_fields"] = [
        {"label": o["label"], "value": o["field"]["value"]} for o in licence["other_fields"]
    ]
    return values


def save(client, doc_id, values, acknowledged=False):
    return client.put(
        f"/api/documents/{doc_id}/record",
        json={"values": values, "acknowledged_warnings": acknowledged},
    )


def test_saving_the_unedited_form_records_no_changes(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)

    response = save(client, state["document"]["id"], values_from(state))

    assert response.status_code == 200
    assert response.json()["changed_fields"] == []
    assert response.json()["issues"] == []


def test_edits_are_recorded_as_a_diff_against_the_ai_reading(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    values = values_from(state)
    values["full_name"] = "ROHAN A DESHMUKH"
    values["blood_group"] = "B+"
    values["vehicle_classes"].append({"code": "HMV"})

    response = save(client, state["document"]["id"], values)

    assert response.status_code == 200
    assert set(response.json()["changed_fields"]) == {"full_name", "blood_group", "vehicle_classes"}


def test_saved_values_are_returned_with_the_document_and_mark_it_saved(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    doc_id = state["document"]["id"]
    values = values_from(state)
    values["address"] = "  Corrected address  "
    values["guardian_name"] = "   "  # blank means "no value"

    save(client, doc_id, values)
    reloaded = client.get(f"/api/documents/{doc_id}").json()

    assert reloaded["document"]["saved"] is True
    assert reloaded["saved_values"]["address"] == "Corrected address"
    assert reloaded["saved_values"]["guardian_name"] is None
    assert reloaded["saved_at"] is not None
    # The AI reading itself is untouched, so the UI can still show what the model said.
    assert reloaded["extraction"]["licence"]["address"]["value"].startswith("Flat No. 302")


def test_resaving_diffs_against_the_ai_reading_not_the_previous_save(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    doc_id = state["document"]["id"]
    edited = {**values_from(state), "full_name": "FIRST EDIT"}
    assert save(client, doc_id, edited).json()["changed_fields"] == ["full_name"]

    reverted = values_from(state)
    assert save(client, doc_id, reverted).json()["changed_fields"] == []


# ---- validation --------------------------------------------------------------------------------


def test_hard_errors_block_saving_and_say_which_field(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    values = {**values_from(state), "date_of_birth": "12-08-1990", "date_of_expiry": "2010-01-01"}

    response = save(client, state["document"]["id"], values)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    by_code = {d["code"]: d["field"] for d in error["details"]}
    assert by_code["DATE_UNPARSEABLE"] == "date_of_birth"
    assert by_code["EXPIRY_BEFORE_ISSUE"] == "date_of_expiry"
    assert [r["saved"] for r in client.get("/api/documents").json()] == [False]  # still a draft


def test_warnings_need_acknowledgement_then_save(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    doc_id = state["document"]["id"]
    expired = {**values_from(state), "date_of_issue": "2010-01-01", "date_of_expiry": "2020-01-01"}

    first = save(client, doc_id, expired)
    assert first.status_code == 409
    err = first.json()["error"]
    assert err["code"] == "CONFIRMATION_REQUIRED"
    assert [d["code"] for d in err["details"]] == ["LICENCE_EXPIRED"]

    second = save(client, doc_id, expired, acknowledged=True)
    assert second.status_code == 200
    assert [i["code"] for i in second.json()["issues"]] == ["LICENCE_EXPIRED"]


def test_client_cannot_skip_server_validation_by_acknowledging(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    bad = {**values_from(state), "date_of_birth": "2999-01-01"}

    response = save(client, state["document"]["id"], bad, acknowledged=True)

    assert response.status_code == 422  # errors are never acknowledgeable


def test_oversized_or_malformed_input_is_rejected_without_echoing_it(make_client):
    client = make_client(FakeLlm(single(sample1_read())))
    state = upload(client)
    doc_id = state["document"]["id"]

    too_long = {**values_from(state), "address": "A" * 5000}
    r = save(client, doc_id, too_long)
    assert r.status_code == 422 and "AAAAAAAAAA" not in r.text

    too_many = {**values_from(state), "vehicle_classes": [{"code": "X"}] * 31}
    assert save(client, doc_id, too_many).status_code == 422

    wrong_type = {**values_from(state), "full_name": {"$ne": ""}}
    assert save(client, doc_id, wrong_type).status_code == 422


def test_cannot_save_a_picker_document(make_client):
    client = make_client(FakeLlm(multiple([20, 5, 845, 515], [20, 515, 850, 995])))
    state = upload(client)
    assert save(client, state["document"]["id"], {}).status_code == 422


def test_manual_entry_documents_can_be_filled_in_and_saved(make_client):
    client = make_client(llm=None)
    state = upload(client)
    assert state["outcome"] == "manual_entry"
    values = {
        "full_name": "PRIYA SHARMA",
        "licence_number": "DL-0420110005678",
        "date_of_birth": "1992-03-25",
        "date_of_expiry": "2038-04-09",
        "vehicle_classes": [{"code": "LMV", "note": "NT"}],
    }

    response = save(client, state["document"]["id"], values)

    assert response.status_code == 200
    assert "full_name" in response.json()["changed_fields"]  # everything was typed by the human


def test_saving_keeps_a_document_past_the_unsaved_ttl(make_client):
    client = make_client(
        FakeLlm(single(sample1_read()), single(sample2_read()), single(numbered_reads(1)[0])),
        unsaved_ttl_hours=0,
    )
    kept = upload(client)
    save(client, kept["document"]["id"], values_from(kept))
    dropped = upload(client)

    upload(client)  # triggers the purge of expired *unsaved* documents

    assert client.get(f"/api/documents/{kept['document']['id']}").status_code == 200
    assert client.get(f"/api/documents/{dropped['document']['id']}").status_code == 404
