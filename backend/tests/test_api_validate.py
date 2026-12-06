from fastapi.testclient import TestClient

from app.main import create_app


def client(settings):
    return TestClient(create_app(settings, ocr_fn=lambda _: []))


def test_validate_returns_the_same_issues_the_save_endpoint_enforces(settings):
    with client(settings) as c:
        response = c.post(
            "/api/validate",
            json={
                "full_name": "A B",
                "licence_number": "X1",
                "date_of_birth": "2999-01-01",
                "date_of_expiry": "not-a-date",
                "vehicle_classes": [],
            },
        )

    assert response.status_code == 200
    by_code = {i["code"]: i for i in response.json()}
    assert by_code["DOB_IN_FUTURE"]["severity"] == "error"
    assert by_code["DATE_UNPARSEABLE"]["field"] == "date_of_expiry"
    assert by_code["LICENCE_NUMBER_FORMAT"]["severity"] == "warning"
    assert by_code["MISSING_FIELD"]["severity"] == "warning"


def test_validate_accepts_a_clean_form(settings):
    with client(settings) as c:
        response = c.post(
            "/api/validate",
            json={
                "full_name": "ROHAN",
                "licence_number": "MH12 20190001234",
                "date_of_birth": "1990-08-12",
                "date_of_issue": "2019-06-16",
                "date_of_expiry": "2034-06-15",
                "vehicle_classes": [{"code": "LMV"}],
            },
        )
    assert response.json() == []


def test_validate_rejects_oversized_input(settings):
    with client(settings) as c:
        response = c.post("/api/validate", json={"address": "A" * 5000})
    assert response.status_code == 422
    assert "AAAAAAAAAA" not in response.text
