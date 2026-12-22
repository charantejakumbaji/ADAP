"""Single-notice extraction, with no real Gmail, Groq or Neon access."""

import json
from uuid import UUID

import httpx
import pytest
from sqlalchemy import select

from app.ai.config import AISettings
from app.ai.samples import MANUAL_NOTICES
from app.db.models import AIRun, Communication, Task
from app.services.manual_extraction import ManualExtractor

ASSIGNMENT = "Cloud computing assignment"


@pytest.fixture
def inbox(client):
    client.headers["X-CSRF-Token"] = client.post("demo/sessions").json()["csrf_token"]
    assert client.post("accounts/gmail/authorize", json={}).is_success
    account = client.get("accounts").json()["accounts"][0]["id"]
    assert client.post(f"accounts/{account}/sync").status_code == 202
    assert client.app.state.sync_service.run_one()
    return account


def notices(client, inbox):
    response = client.get(f"accounts/{inbox}/communications?limit=100")
    assert response.status_code == 200, response.text
    return {row["subject"].removeprefix("[Demo] "): row for row in response.json()["items"]}


def endpoint(message):
    return f"communications/{message['id']}/extract"


def groq(client, handler, key="test-key"):
    settings = AISettings(_env_file=None, ai_provider="groq", groq_api_key=key)
    client.app.state.manual_extractor = ManualExtractor(settings, httpx.MockTransport(handler))


def reply(quote=MANUAL_NOTICES[ASSIGNMENT]):
    content = {"candidates": [{
        "title": ASSIGNMENT, "action": "Submit", "category": "assignment",
        "deadline_date": "2027-03-18", "eligibility_text": None, "evidence": [quote],
    }]}
    return httpx.Response(200, json={"choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(content)}}
    ]})


def test_demo_actions_and_saved_review(client, inbox):
    rows = notices(client, inbox)
    assert {title for title, row in rows.items() if row["extraction"]} == set(MANUAL_NOTICES)
    assert all(rows[t]["extraction"]["status"] == "ready" for t in MANUAL_NOTICES)
    quiz = client.post(endpoint(rows["Database Systems quiz"])).json()
    assert quiz["provider"] == "mock" and quiz["tasks"][0]["needs_review"]
    seminar = endpoint(rows["Research seminar"])
    result = client.post(seminar).json()
    assert result["status"] == "success" and result["tasks"] == []
    assert client.post(seminar).json() == result
    assert notices(client, inbox)["Database Systems quiz"]["extraction"] == quiz


def test_one_request_with_verified_source_and_replay_after_edit(client, inbox):
    calls = []

    def handle(request):
        calls.append(json.loads(request.content)["messages"][1]["content"])
        assert client.post(path).status_code == 409
        return reply()

    groq(client, handle)
    row = notices(client, inbox)[ASSIGNMENT]
    path = endpoint(row)
    assert row["extraction"]["provider"] == "groq" and not calls
    response = client.post(path).json()
    assert response["status"] == "success"
    task = response["tasks"][0]
    assert task["action"] == "Submit"
    detail = f"tasks/{task['id']}"
    assert client.patch(detail, json={"expected_version": 1, "action": "Submit worksheet"}).is_success
    assert client.post(path).json()["tasks"][0]["action"] == "Submit worksheet"
    assert notices(client, inbox)[ASSIGNMENT]["extraction"] == client.post(path).json()
    assert calls == [f"Subject: {ASSIGNMENT}\nBody: {MANUAL_NOTICES[ASSIGNMENT]}"]
    assert client.delete(f"accounts/{inbox}").is_success
    assert client.post(path).status_code == 404
    with client.app.state.session_factory() as db:
        assert db.scalar(select(AIRun)) is None and db.scalar(select(Task)) is None


def test_only_exact_owned_demo_notices(client, inbox, client_factory, credentials):
    groq(client, lambda request: pytest.fail("Unexpected external call"))
    rows = notices(client, inbox)
    row = rows[ASSIGNMENT]
    path = endpoint(row)
    assert client.post(path, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post(endpoint(rows["Operating Systems assignment"])).status_code == 404
    other = client_factory(app=client.app)
    other.headers["X-CSRF-Token"] = other.post("demo/sessions").json()["csrf_token"]
    assert other.post(path).status_code == 404
    real = client_factory(app=client.app)
    real.headers["X-CSRF-Token"] = real.post("auth/register", json=credentials).json()["csrf_token"]
    assert real.post(path).status_code == 404
    with client.app.state.session_factory.begin() as db:
        db.scalar(select(Communication).where(Communication.id == UUID(row["id"]))).body_excerpt = "Changed"
    assert notices(client, inbox)[ASSIGNMENT]["extraction"] is None
    assert client.post(path).status_code == 404


def test_provider_failure_retry_and_unverified_quotes(client, inbox):
    replies = iter([httpx.Response(429, text="private details"), reply("Invented"), reply()])
    groq(client, lambda request: next(replies))
    path = endpoint(notices(client, inbox)[ASSIGNMENT])
    limited = client.post(path).json()
    assert limited["status"] == "failed" and "rate limit" in limited["error"]
    assert "private details" not in str(limited)
    invalid = client.post(path).json()
    assert invalid["status"] == "failed" and not invalid["tasks"]
    assert client.post(path).json()["status"] == "success"


def test_missing_key_and_disconnection_during_call(client, inbox):
    groq(client, lambda request: pytest.fail("Missing key"), key="")
    row = notices(client, inbox)[ASSIGNMENT]
    assert row["extraction"]["status"] == "unavailable"
    assert client.post(endpoint(row)).status_code == 503

    def disconnect(request):
        assert client.post(f"accounts/{inbox}/disconnect").is_success
        return reply()

    groq(client, disconnect)
    result = client.post(endpoint(row)).json()
    assert result["status"] == "unavailable" and result["tasks"] == []
    assert client.post(endpoint(row)).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(Task).where(Task.title == ASSIGNMENT)) is None
