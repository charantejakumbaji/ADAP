"""Human review API through actual demo sync, isolated SQLite and signed-in sessions."""
from uuid import uuid4

import pytest


@pytest.fixture
def queue(client):
    student = client.post("demo/sessions").json()
    client.headers["X-CSRF-Token"] = student["csrf_token"]
    assert client.post("accounts/gmail/authorize", json={}).is_success
    account = client.get("accounts").json()["accounts"][0]["id"]
    assert client.post(f"accounts/{account}/sync").is_success
    assert client.app.state.sync_service.run_one()
    response = client.get("reviews")
    assert response.status_code == 200, response.text
    return response.json()


def proposal(queue, reason):
    return next(item for item in queue["proposals"] if item["reason"] == "CONFIRM_" + reason)


def decision(item):
    target, = item["targets"]
    return {"decision": "confirm", "task_id": target["id"], "expected_version": target["version"]}


def test_queue_and_partial_correction(client, queue):
    assert queue["total"] == client.get("reviews/count").json()["total"] == 9
    assert len(queue["tasks"]) == 6 and len(queue["proposals"]) == 3
    item = proposal(queue, "EXTENSION")
    assert "5 October" in item["source"]["quotes"][0]
    assert client.get(f"communications/{item['source']['id']}/gmail").status_code == 404
    task = item["targets"][0]
    path = f"tasks/{task['id']}"
    edit = {"expected_version": 1, "action": "Apply through the portal"}
    assert client.patch(path, json=edit, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    saved = client.patch(path, json=edit).json()
    assert saved["version"] == 2 and saved["protected_fields"] == ["action"]
    assert "deadline" in saved["review_reasons"] and "action" not in saved["review_reasons"]
    assert client.patch(path, json=edit).status_code == 409
    remaining = client.patch(path, json={
        "expected_version": 2, "deadline": {"day": "2027-09-28", "clock": "17:00"},
        "title": "Edited internship", "eligibility": "Third-year students", "category": "event",
    }).json()
    assert remaining["deadline_at"] == "2027-09-28T11:30:00Z" and remaining["version"] == 3
    assert remaining["kind"] == "event" and remaining["eligibility_text"] == "Third-year students"
    assert not remaining["review_reasons"]
    assert set(remaining["protected_fields"]) == {"action", "deadline", "eligibility", "title", "category"}
    assert client.get("reviews/count").json()["total"] == 8
    assert client.patch(path, json={"expected_version": 3, "title": remaining["title"]}).json()["version"] == 3
    revisions = client.get(path + "/revisions").json()["items"]
    assert revisions[0]["changed_fields"]["title"] == {"old": task["title"], "new": remaining["title"]}
    assert revisions[0]["actor"] == "student" and revisions[0]["source_id"] is None
    assert client.patch(path, json={"expected_version": 3, "deadline": None}).json()["review_reasons"] == ["deadline"]
    for invalid in ({"title": "  "}, {"category": None}, {"deadline": {"day": "2027-02-29"}},
                    {"deadline": {"day": "2027-01-01", "clock": "24:00"}}, {"user_id": str(uuid4())}, {}):
        assert client.patch(path, json={"expected_version": 4, **invalid}).status_code == 422


@pytest.mark.parametrize("reason", ["EXTENSION", "CANCELLATION", "DUPLICATE"])
def test_confirm_requires_an_eligible_versioned_match_and_is_one_time(client, queue, reason):
    notice = proposal(queue, reason)
    route = f"extractions/{notice['id']}/resolve"
    payload = decision(notice)
    if reason == "EXTENSION":
        assert client.post(route, json=payload).status_code == 422
        payload["deadline"] = {"day": "2027-10-05"}
    assert client.post(route, json={**payload, "expected_version": 12}).status_code == 409
    unrelated = next(item for item in queue["tasks"] if item["category"] == "exam")
    assert client.post(route, json={**payload, "task_id": unrelated["id"]}).status_code == 409
    assert client.post(route, json=payload).json() == {"task_id": payload["task_id"]}
    assert client.post(route, json=payload).status_code == 409
    path = f"tasks/{payload['task_id']}"
    current = client.get(path).json()
    assert notice["source"]["id"] in {s["id"] for s in current["sources"]}
    history = client.get(path + "/revisions").json()["items"]
    if reason == "DUPLICATE":
        assert current["version"] == len(history) == 1
        assert client.get("tasks").json()["total"] == 7
    else:
        assert current["version"] == 2 and history[0]["source_id"] == notice["source"]["id"]
        if reason == "EXTENSION":
            assert current["deadline_date"] == "2027-10-05" and "deadline" not in current["review_reasons"]
        else:
            assert current["notice_state"] == "cancelled" and current["progress"] == "open"
            assert all(t["id"] != current["id"] for t in client.get("reviews").json()["tasks"])
    assert len(client.get("reviews").json()["proposals"]) == 2


def test_separate_reject_replay_and_isolation(client, queue, client_factory, credentials):
    item = proposal(queue, "DUPLICATE")
    path = f"extractions/{item['id']}/resolve"
    original = item["targets"][0]
    task_path = f"tasks/{original['id']}"
    other = client_factory(app=client.app)
    assert other.get("reviews").status_code == 401
    session = other.post("auth/register", json=credentials).json()
    other.headers["X-CSRF-Token"] = session["csrf_token"]
    assert other.get("reviews").json()["total"] == other.get("reviews/count").json()["total"] == 0
    assert other.post(path, json={"decision": "reject"}).status_code == 404
    stranger = client_factory(app=client.app)
    stranger.headers["X-CSRF-Token"] = stranger.post("demo/sessions").json()["csrf_token"]
    assert stranger.get("reviews").json()["total"] == 0
    assert stranger.post(path, json={"decision": "reject"}).status_code == 404
    assert stranger.patch(task_path, json={"expected_version": 1, "action": "Changed"}).status_code == 404
    extension = proposal(queue, "EXTENSION")
    assert client.post(f"extractions/{extension['id']}/resolve", json={"decision": "reject"}).is_success
    separate = client.post(path, json={"decision": "separate"}).json()["task_id"]
    assert separate != original["id"]
    assert client.get(f"tasks/{separate}/revisions").json()["items"][0]["reason_code"] == "KEPT_SEPARATE"
    assert client.get(task_path).json() == original
    assert client.post(f"accounts/{item['account_id']}/sync").is_success
    assert client.app.state.sync_service.run_one()
    assert client.get("tasks").json()["total"] == 8
    assert len(client.get("reviews").json()["proposals"]) == 1
    assert client.delete(f"accounts/{item['account_id']}").is_success
    assert client.get("reviews").json()["total"] == 0


def test_cannot_apply_to_same_thread_in_another_inbox_or_shorten_deadline(client, queue):
    item = proposal(queue, "EXTENSION")
    route = f"extractions/{item['id']}/resolve"
    assert client.post("accounts/gmail/authorize", json={}).is_success
    second = next(row["id"] for row in client.get("accounts").json()["accounts"]
                  if row["id"] != item["account_id"])
    assert client.post(f"accounts/{second}/sync").is_success
    assert client.app.state.sync_service.run_one()
    second_item = next(row for row in client.get("reviews").json()["proposals"]
                       if row["reason"] == item["reason"] and row["account_id"] == second)
    body = {**decision(second_item), "deadline": {"day": "2027-10-05"}}
    assert client.post(route, json=body).status_code == 409
    task_id = decision(item)["task_id"]
    assert client.patch(f"tasks/{task_id}", json={
        "expected_version": 1, "deadline": {"day": "2027-10-05", "clock": "17:00"},
    }).is_success
    new = {**decision(item), "expected_version": 2, "deadline": {"day": "2027-10-05", "clock": "16:59"}}
    assert client.post(route, json=new).status_code == 422
    new["deadline"]["clock"] = "17:01"
    assert client.post(route, json=new).is_success
    assert client.get(f"tasks/{task_id}").json()["deadline_at"] == "2027-10-05T11:31:00Z"
