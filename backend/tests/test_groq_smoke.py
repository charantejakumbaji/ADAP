"""Exercise the Groq experiment offline with a fake key and a local HTTP transport."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.ai.base import ExtractionError
from app.ai.config import AISettings, create_provider
from app.ai.groq_smoke import run_check
from app.ai.workshop import workshop_item


KEY = "fake-key-for-offline-tests"
PRIVATE = "provider-content-must-stay-private"
ANSWER = {
    "title": "Campus Robotics Workshop",
    "category": "event",
    "action": "Register",
    "deadline_date": "2027-02-12",
    "eligibility_text": None,
    "evidence": [
        "Register for the Campus Robotics Workshop by 12 February 2027.",
        "Eligibility criteria will be announced later.",
    ],
}


def _completion(content, finish_reason="stop"):
    choice = {"finish_reason": finish_reason, "message": {"content": content}}
    return httpx.Response(200, json={"choices": [choice], "id": PRIVATE})


def _run(capsys, reply):
    requests = []

    def handler(request):
        requests.append(request)
        if isinstance(reply, httpx.TimeoutException):
            raise reply
        return reply

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        settings = AISettings(_env_file=None, ai_provider="groq", groq_api_key=KEY)
        status = run_check(create_provider(settings, client))
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert KEY not in output and PRIVATE not in output
    assert len(requests) == 1
    return status, output, requests


def test_single_synthetic_notice_with_unresolved_eligibility(capsys):
    status, output, requests = _run(capsys, _completion(json.dumps(ANSWER)))
    assert status == 0
    assert "Needs review" in output and "eligibility" in output.lower()
    assert "2027-02-12" in output
    assert all(quote not in output for quote in ANSWER["evidence"])

    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert KEY.encode() not in request.content
    payload = json.loads(request.content)
    assert payload["model"] == "openai/gpt-oss-20b"
    assert not payload.get("tools")
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]
    assert payload["messages"][1]["content"] == " ".join(ANSWER["evidence"])
    response_format = payload["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    schema = response_format["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(ANSWER)


def _reject_http(request):
    pytest.fail("Unexpected outbound request")


def test_default_mock_passes_offline(capsys, monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings = AISettings(_env_file=None)
    assert settings.ai_provider == "mock"
    with httpx.Client(transport=httpx.MockTransport(_reject_http)) as client:
        assert run_check(create_provider(settings, client)) == 0
    output = capsys.readouterr().out
    assert "Mock (offline)" in output
    assert "Needs review" in output


def test_selection_reads_environment_and_rejects_unknown_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "groq")
    assert AISettings(_env_file=None).ai_provider == "groq"
    monkeypatch.setenv("AI_PROVIDER", PRIVATE)
    with pytest.raises(ValidationError) as error:
        AISettings(_env_file=None)
    assert PRIVATE not in str(error.value)


def test_missing_groq_key_fails_without_switching_to_mock():
    settings = AISettings(_env_file=None, ai_provider="groq", groq_api_key="")
    with httpx.Client(transport=httpx.MockTransport(_reject_http)) as client:
        with pytest.raises(ExtractionError, match="GROQ_API_KEY"):
            create_provider(settings, client)


@pytest.mark.parametrize("update", [
    {"is_demo": False},
    {"source_type": "gmail"},
    {"body_excerpt": "Different notice. Never send this."},
])
def test_groq_blocks_other_content_before_http(update):
    settings = AISettings(_env_file=None, ai_provider="groq", groq_api_key=KEY)
    with httpx.Client(transport=httpx.MockTransport(_reject_http)) as client:
        provider = create_provider(settings, client)
    with pytest.raises(ExtractionError, match="message source|approved synthetic"):
            provider.extract(workshop_item().model_copy(update=update))


@pytest.mark.parametrize("change", [
    {"deadline_date": "2027-02-30"},
    {"deadline_date": "2027-02-13"},
    {"category": "exam"},
    {"eligibility_text": "All students"},
    {"action": "Pay"},
    {"evidence": [ANSWER["evidence"][0], PRIVATE]},
    {"evidence": [ANSWER["evidence"][0]]},
    {"evidence": []},
    {"unexpected": PRIVATE},
])
def test_rejects_unsupported_facts_or_evidence(capsys, change):
    status, _, _ = _run(capsys, _completion(json.dumps(ANSWER | change)))
    assert status != 0


@pytest.mark.parametrize("reply", [
    httpx.Response(401, text=PRIVATE),
    httpx.Response(429, text=PRIVATE),
    httpx.ReadTimeout(PRIVATE),
    httpx.Response(200, text=PRIVATE),
    _completion(" " * 65536 + json.dumps(ANSWER)),
    httpx.Response(200, json={"choices": [], "id": PRIVATE}),
    _completion(PRIVATE),
    _completion(None),
    _completion(json.dumps(ANSWER), finish_reason="length"),
])
def test_provider_failures_are_safe(capsys, reply):
    status, _, _ = _run(capsys, reply)
    assert status != 0
