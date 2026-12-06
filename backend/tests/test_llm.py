from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode
from app.services.llm import GeminiClient, ImagePart, build_llm_client


class Answer(BaseModel):
    value: str


class StubModels:
    """Stands in for client.models; plays back a script of results or exceptions."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


def make_client(*script, max_attempts=3):
    sleeps: list[float] = []
    client = GeminiClient("test-key", max_attempts=max_attempts, sleep=sleeps.append)
    stub = StubModels(*script)
    client._client = SimpleNamespace(models=stub)
    return client, stub, sleeps


def call(client):
    return client.generate_structured(
        model="m",
        system="sys",
        prompt="p",
        schema=Answer,
        image=ImagePart(data=b"\x89PNG", mime="image/png"),
    )


def code_of(client) -> ErrorCode:
    with pytest.raises(AppError) as exc:
        call(client)
    return exc.value.code


def test_success_parses_into_the_schema_and_sends_image_and_config():
    client, stub, sleeps = make_client('{"value": "ok"}')

    assert call(client) == Answer(value="ok")

    sent = stub.calls[0]
    assert sent["model"] == "m"
    assert len(sent["contents"]) == 2  # image part + prompt text
    assert sent["config"].temperature == 0.0
    assert sent["config"].response_mime_type == "application/json"
    assert sent["config"].system_instruction == "sys"
    assert sleeps == []


def test_transient_rate_limit_is_retried_with_backoff():
    client, stub, sleeps = make_client(
        genai_errors.ClientError(429, {}), genai_errors.ServerError(503, {}), '{"value": "ok"}'
    )

    assert call(client).value == "ok"
    assert len(stub.calls) == 3
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0]  # exponential


def test_persistent_rate_limit_becomes_llm_rate_limited():
    client, stub, _ = make_client(*[genai_errors.ClientError(429, {})] * 3)
    assert code_of(client) == ErrorCode.LLM_RATE_LIMITED
    assert len(stub.calls) == 3


def test_persistent_server_error_becomes_llm_unavailable():
    client, _, _ = make_client(*[genai_errors.ServerError(500, {})] * 3)
    assert code_of(client) == ErrorCode.LLM_UNAVAILABLE


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_client_errors_are_not_retried(status):
    client, stub, sleeps = make_client(genai_errors.ClientError(status, {}))
    assert code_of(client) == ErrorCode.LLM_UNAVAILABLE
    assert len(stub.calls) == 1 and sleeps == []


def test_timeouts_are_retried_then_reported():
    client, stub, _ = make_client(*[httpx.ReadTimeout("slow")] * 3)
    assert code_of(client) == ErrorCode.LLM_TIMEOUT
    assert len(stub.calls) == 3


def test_network_failure_is_retried_as_unavailable():
    client, _, _ = make_client(*[httpx.ConnectError("down")] * 3)
    assert code_of(client) == ErrorCode.LLM_UNAVAILABLE


def test_unexpected_exception_is_wrapped_and_not_retried():
    client, stub, _ = make_client(RuntimeError("secret licence text"))
    with pytest.raises(AppError) as exc:
        call(client)
    assert exc.value.code == ErrorCode.LLM_UNAVAILABLE
    assert "secret" not in exc.value.message
    assert len(stub.calls) == 1


@pytest.mark.parametrize("text", ["not json at all", '{"wrong": 1}', "", "   ", None])
def test_unusable_output_is_llm_bad_output(text):
    client, stub, _ = make_client(text)
    assert code_of(client) == ErrorCode.LLM_BAD_OUTPUT
    assert len(stub.calls) == 1  # no pointless retry of a deterministic bad answer


def test_bad_output_error_does_not_echo_the_model_text():
    client, _, _ = make_client('{"value": 123456789012, "pii": "Priya Sharma"}')
    with pytest.raises(AppError) as exc:
        call(client)
    assert "Priya" not in exc.value.message


def test_build_llm_client_is_none_without_a_key():
    assert build_llm_client(None) is None
    assert build_llm_client("") is None
    assert isinstance(build_llm_client("abc"), GeminiClient)


def test_api_rejections_log_their_reason_so_a_retired_model_is_diagnosable(caplog):
    reason = {"error": {"status": "NOT_FOUND", "message": "This model is no longer available."}}
    client, _, _ = make_client(genai_errors.ClientError(404, reason))

    with caplog.at_level("WARNING", logger="app.services.llm"):
        assert code_of(client) == ErrorCode.LLM_UNAVAILABLE

    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "404" in logged and "no longer available" in logged


def test_other_exceptions_log_only_their_type_never_their_text(caplog):
    client, _, _ = make_client(RuntimeError("PRIYA SHARMA DL-0420110005678"))

    with caplog.at_level("WARNING", logger="app.services.llm"):
        code_of(client)

    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "RuntimeError" in logged
    assert "PRIYA" not in logged and "DL-04" not in logged
