import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def dist(tmp_path):
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<!doctype html><title>Licence reader</title>")
    (root / "assets" / "app.js").write_text("console.log('hi')")
    return root


def client(settings, dist=None, **overrides):
    s = settings.model_copy(update={"frontend_dir": dist, **overrides})
    return TestClient(create_app(s, ocr_fn=lambda _: []))


def test_the_built_ui_is_served_at_the_root(settings, dist):
    with client(settings, dist) as c:
        page = c.get("/")
        asset = c.get("/assets/app.js")

    assert page.status_code == 200 and "Licence reader" in page.text
    assert asset.status_code == 200 and "console.log" in asset.text


def test_app_pages_get_a_strict_content_security_policy(settings, dist):
    with client(settings, dist) as c:
        csp = c.get("/").headers["content-security-policy"]

    assert "script-src 'self'" in csp and "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp and "base-uri 'none'" in csp
    assert "unsafe-eval" not in csp and "script-src 'self' 'unsafe-inline'" not in csp


def test_api_responses_get_the_locked_down_policy(settings, dist):
    with client(settings, dist) as c:
        health = c.get("/api/health")

    assert health.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert health.json()["status"] == "ok"  # the static mount does not shadow the API


def test_unknown_api_paths_are_a_json_404_not_the_ui(settings, dist):
    with client(settings, dist) as c:
        for method in ("get", "post", "put", "delete"):
            response = getattr(c, method)("/api/nope")
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "NOT_FOUND"


def test_api_docs_are_reachable_without_a_csp_that_would_break_them(settings, dist):
    with client(settings, dist) as c:
        docs = c.get("/docs")
    assert docs.status_code == 200
    assert "content-security-policy" not in docs.headers


def test_static_serving_cannot_escape_its_directory(settings, dist, tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    with client(settings, dist) as c:
        for path in ("/../secret.txt", "/..%2fsecret.txt", "/%2e%2e/secret.txt"):
            response = c.get(path)
            assert "top secret" not in response.text


def test_without_a_build_the_api_still_works(settings, tmp_path):
    with client(settings, tmp_path / "missing") as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/").status_code == 404


def test_hsts_only_when_served_over_https(settings, dist):
    with client(settings, dist) as c:
        assert "strict-transport-security" not in c.get("/").headers
    with client(settings, dist, cookie_secure=True) as c:
        assert "max-age" in c.get("/").headers["strict-transport-security"]


def test_app_routes_fall_back_to_the_app_so_reloads_and_shared_links_work(settings, dist):
    with client(settings, dist) as c:
        for path in ("/upload", "/licences/0123456789abcdef0123456789abcdef", "/licences"):
            response = c.get(path)
            assert response.status_code == 200, path
            assert "Licence reader" in response.text  # index.html


def test_a_missing_file_is_still_a_404_not_the_app(settings, dist):
    with client(settings, dist) as c:
        assert c.get("/assets/missing.js").status_code == 404
        assert c.get("/theme-init.js").status_code == 404


def test_the_fallback_does_not_expose_files_outside_the_build(settings, dist, tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    with client(settings, dist) as c:
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/licences/../../secret.txt"):
            assert "top secret" not in c.get(path).text
