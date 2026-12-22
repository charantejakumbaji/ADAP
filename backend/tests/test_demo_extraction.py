"""Milestone 3 answer key and the demo-only task preview."""

from uuid import uuid4

import pytest

from app.connectors import MockGmailConnector
from app.services.demo_extraction import LEGACY_ASSIGNMENT, extract_demo_task


@pytest.mark.parametrize("title,category,deadline,reasons", [
    ("Operating Systems assignment", "assignment", "2027-01-08", ()),
    ("Mid-semester exam timetable", "exam", None, ("date_unclear",)),
    ("Monsoon Labs software internship", "internship", None, ("date_unclear",)),
    ("48-hour campus hackathon", "event", None, ("date_unclear",)),
    ("Need-based engineering scholarship", "scholarship", None, ("date_unclear", "eligibility_unclear")),
    ("Robotics lab demo slots", "event", None, ("date_unclear",)),
    ("Monsoon Labs internship deadline extended", "internship", None, ("date_unclear", "notice_changed")),
    ("Makers club orientation cancelled", "event", None, ("notice_changed",)),
    ("Example of untrusted email text", None, None, ()),
    ("Campus notebook sale", None, None, ()),
])
def test_synthetic_answer_key(title, category, deadline, reasons):
    batch = MockGmailConnector().batch(
        None, None, source_account=uuid4(), lookback_days=30, message_cap=100,
        excerpt_chars=2000, include_promotions=True, include_social=True,
    )
    item = next(item for item in batch.items if item.subject == f"[Demo] {title}")
    candidate = extract_demo_task(item)
    if category is None:
        assert candidate is None
        return
    assert candidate is not None
    assert candidate.category == category
    assert candidate.model_dump(mode="json")["deadline_date"] == deadline
    assert candidate.review_reasons == reasons
    for span in candidate.evidence:
        assert item.body_excerpt[span.start:span.end] == span.quote
    assert extract_demo_task(item.model_copy(update={"is_demo": False})) is None
    assert extract_demo_task(item.model_copy(update={"body_excerpt": item.body_excerpt + " Extra text."})) is None
    if title == "Operating Systems assignment":
        legacy = extract_demo_task(item.model_copy(update={"body_excerpt": LEGACY_ASSIGNMENT}))
        assert legacy is not None and legacy.deadline_date is None
        assert legacy.review_reasons == ("date_unclear",)


def test_tasks_require_sign_in_and_follow_owned_demo_imports(client, client_factory, credentials):
    assert client.get("tasks").status_code == 401
    real = client_factory(app=client.app)
    assert real.post("auth/register", json=credentials).status_code == 201
    assert real.get("tasks").json()["items"] == []

    demo = client.post("demo/sessions").json()
    client.headers["X-CSRF-Token"] = demo["csrf_token"]
    assert client.get("tasks").json()["items"] == []
    assert client.post("accounts/gmail/authorize", json={}).status_code == 200
    account_id = client.get("accounts").json()["accounts"][0]["id"]
    assert client.post(f"accounts/{account_id}/sync").status_code == 202
    assert client.app.state.sync_service.run_one()
    tasks = client.get("tasks").json()["items"]
    assert len(tasks) == 7
    assert sum(item["title"] == "Monsoon Labs software internship" for item in tasks) == 1

    other_demo = client_factory(app=client.app)
    assert other_demo.post("demo/sessions").status_code == 201
    assert other_demo.get("tasks").json()["items"] == []

    assert client.delete(f"accounts/{account_id}").status_code == 200
    assert client.get("tasks").json()["items"] == []
