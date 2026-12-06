import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode
from app.main import create_app


class Body(BaseModel):
    name: str


@pytest.fixture
def client(settings):
    app = create_app(settings)

    @app.get("/boom/app-error")
    def app_error():
        raise AppError(ErrorCode.NOT_A_LICENCE, "That does not look like a licence.", field="file")

    @app.get("/boom/crash")
    def crash():
        raise RuntimeError("secret passport number 12345")

    @app.post("/boom/validate")
    def validate(body: Body):
        return body

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["llm"] is False  # the test settings have no API key


def test_security_headers_present(client):
    headers = client.get("/api/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"


def test_app_error_envelope(client):
    response = client.get("/boom/app-error")
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "NOT_A_LICENCE",
            "message": "That does not look like a licence.",
            "field": "file",
        }
    }


def test_validation_error_does_not_echo_input(client):
    response = client.post("/boom/validate", json={"name": 123, "ssn": "999-99-9999"})
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert "999-99-9999" not in response.text
    assert body["details"][0]["field"] == "name"


def test_unhandled_error_does_not_leak_details(client):
    response = client.get("/boom/crash")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"
    assert "passport" not in response.text


def test_cors_allows_only_configured_origin(client):
    ok = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options(
        "/api/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def test_startup_creates_database_and_upload_dir(settings, client):
    assert (settings.resolved_data_dir / "app.db").exists()
    assert settings.uploads_dir.is_dir()
