"""Run the real demo worker and inspect its in-memory database in new sessions."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.ai.samples import review_samples
from app.connectors import SyncBatch
from app.db.models import AIRun, Communication, ConnectedAccount, Extraction, SyncRun, Task, TaskRevision, User
from app.services import task_store
from app.services.task_revisions import confirm_change


def inbox(client):
    session = client.post("demo/sessions").json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    assert client.post("accounts/gmail/authorize", json={}).status_code == 200
    account = client.get("accounts").json()["accounts"][0]
    return UUID(session["id"]), UUID(account["id"])


def sync(client, account_id):
    result = client.post(f"accounts/{account_id}/sync")
    assert result.status_code == 202
    assert client.app.state.sync_service.run_one()
    run_id = result.json()["id"]
    assert client.get(f"sync-runs/{run_id}").json()["status"] == "succeeded"
    return UUID(run_id)


def counts(client):
    with client.app.state.session_factory() as db:
        return tuple(db.scalar(select(func.count()).select_from(model))
                     for model in (AIRun, Extraction, Task, TaskRevision))


@pytest.mark.parametrize("trigger_cleanup", ["worker", "demo login", "inbox deletion"])
def test_cleanup_removes_task_history_before_mailbox(client, client_factory, trigger_cleanup):
    owner, account = inbox(client)
    run = sync(client, account)
    other = client_factory(app=client.app)
    other_owner, other_account = inbox(other)
    sync(other, other_account)

    service = client.app.state.sync_service
    now = datetime.now(UTC)
    with service.sessions.begin() as db:
        # SQLite accepts the original cascade. Require explicit cleanup before
        # deleting the mailbox to catch the ordering issue seen on PostgreSQL.
        db.connection().exec_driver_sql("""
            CREATE TRIGGER require_task_cleanup BEFORE DELETE ON connected_accounts
            WHEN EXISTS (SELECT 1 FROM ai_runs a WHERE a.account_id = OLD.id)
              OR EXISTS (SELECT 1 FROM tasks t WHERE t.account_id = OLD.id)
            BEGIN SELECT RAISE(ABORT, 'Clean up task history before deleting the mailbox'); END
        """)
        if trigger_cleanup != "inbox deletion":
            db.get(User, owner).demo_expires_at = now - timedelta(seconds=1)

    if trigger_cleanup == "worker":
        service.schedule(now)
    elif trigger_cleanup == "demo login":
        assert client.post("demo/sessions").status_code == 201
    else:
        assert client.delete(f"accounts/{account}").status_code == 200

    with service.sessions() as db:
        assert db.get(ConnectedAccount, account) is None
        assert db.get(SyncRun, run) is None
        assert db.scalar(select(Communication).where(Communication.user_id == owner)) is None
        assert (db.get(User, owner) is None) == (trigger_cleanup != "inbox deletion")
        assert db.get(User, other_owner) is not None
        assert db.get(ConnectedAccount, other_account) is not None
    assert counts(client) == (12, 11, 7, 7)


def test_demo_sync_ownership_evidence_replay_and_purge(client):
    owner, account = inbox(client)
    sync_id = sync(client, account)
    assert counts(client) == (12, 11, 7, 7)
    with client.app.state.session_factory() as db:
        runs = db.scalars(select(AIRun)).all()
        assert all((r.user_id, r.account_id, r.sync_run_id) == (owner, account, sync_id) for r in runs)
        assert all(r.duration_ms >= 0 and r.finished_at and r.provider == "mock" for r in runs)
        assert [r.error_code for r in runs if r.status == "blocked"] == ["UNTRUSTED_INSTRUCTIONS"]
        task = db.scalar(select(Task).where(Task.title == "Operating Systems assignment"))
        assert task.deadline_date == date(2027, 1, 8) and task.deadline_state == "date_only"
        assert task.review_reasons == [] and task.version == 1
        revision = db.get(TaskRevision, (owner, account, task.id, 1))
        assert revision.changed_fields["deadline_date"] == {"old": None, "new": "2027-01-08"}
        extraction = db.get(Extraction, (owner, account, revision.extraction_id))
        assert extraction.disposition == "linked" and extraction.task_id == task.id
        assert extraction.facts["deadline_date"] == "2027-01-08"
        assert "evidence" not in extraction.facts
        assert set(extraction.evidence[0]) == {"start", "end"}
        assert extraction.evidence_expires_at > extraction.created_at
        internship = db.scalar(select(Task).where(Task.title == "Monsoon Labs software internship"))
        assert "deadline" in internship.review_reasons and internship.deadline_date is None
        assert len(db.scalars(select(Extraction).where(Extraction.task_id == internship.id)).all()) == 2
        assert len(db.scalars(select(Extraction).where(Extraction.disposition == "pending")).all()) == 3
    sync(client, account)
    assert counts(client) == (12, 11, 7, 7)
    assert client.post(f"accounts/{account}/disconnect").status_code == 200
    assert counts(client) == (12, 11, 7, 7)
    assert client.delete(f"accounts/{account}").status_code == 200
    assert counts(client) == (0, 0, 0, 0)


def test_confirmation_creates_history_and_rejects_stale_or_foreign_changes(client, client_factory):
    owner, account = inbox(client)
    sync(client, account)
    other = client_factory(app=client.app)
    second_owner, second_account = inbox(other)
    sync(other, second_account)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        task = db.scalar(select(Task).where(
            Task.user_id == owner, Task.title == "Monsoon Labs software internship",
        ))
        pending = db.scalar(select(Extraction).where(
            Extraction.user_id == owner, Extraction.resolution_reason == "CONFIRM_EXTENSION",
        ))
        key = dict(user_id=owner, account_id=account, task_id=task.id)
        for wrong in ({"user_id": second_owner}, {"account_id": second_account}):
            with pytest.raises(LookupError):
                confirm_change(db, **(key | wrong), expected_version=1, deadline=date(2027, 1, 1))
        confirmed = datetime.fromisoformat("2027-10-05T17:00:00+05:30")
        confirm_change(db, **key, expected_version=1, deadline=confirmed, extraction_id=pending.id)
        assert task.version == 2 and task.deadline_state == "exact"
        assert task.deadline_date is None and "deadline" not in task.review_reasons
        assert pending.task_id == task.id and pending.disposition == "linked"
    with sessions.begin() as db:
        revision = db.get(TaskRevision, (owner, account, key["task_id"], 2))
        assert revision.change_type == "extended" and revision.extraction_id == pending.id
        assert revision.changed_fields["deadline_at"]["new"] == "2027-10-05T11:30:00+00:00"
        with pytest.raises(ValueError, match="changed"):
            confirm_change(db, **key, expected_version=1, deadline=date(2027, 10, 6))
        fixed = confirm_change(db, **key, expected_version=2, deadline=date(2027, 10, 6))
        assert fixed.deadline_at is None and fixed.version == 3
        assert fixed.protected_fields == ["deadline"]
    sync(client, account)
    assert counts(client) == (24, 22, 14, 16)
    path = f"tasks/{task.id}"
    detail = client.get(path).json()
    assert detail["version"] == 3 and detail["deadline_date"] == "2027-10-06"
    assert "deadline" not in detail["review_details"]
    assert len(detail["sources"]) == 3
    history = client.get(f"{path}/revisions").json()["items"]
    assert [item["version"] for item in history] == [3, 2, 1]
    manual, extension, original = history
    assert manual["actor"] == "student" and manual["source_id"] is None
    assert manual["changed_fields"]["deadline_at"]["old"] == "2027-10-05T11:30:00+00:00"
    assert extension["source_id"] == next(
        s["id"] for s in detail["sources"] if s["reason"] == "STUDENT_CONFIRMED"
    )
    assert original["change_type"] == "created"
    assert other.get(path).status_code == other.get(f"{path}/revisions").status_code == 404
    assert client.delete(f"accounts/{account}").status_code == 200
    assert counts(other) == (12, 11, 7, 7)


def test_two_inboxes_cannot_share_pending_evidence_or_tasks(client):
    owner, first = inbox(client)
    sync(client, first)
    assert client.post("accounts/gmail/authorize", json={}).status_code == 200
    accounts = client.get("accounts").json()["accounts"]
    second = next(UUID(row["id"]) for row in accounts if UUID(row["id"]) != first)
    sync(client, second)
    assert counts(client) == (24, 22, 14, 14)
    page = client.get("tasks?limit=10").json()
    assert page["total"] == 14 and len(page["inboxes"]) == 2
    last = client.get("tasks?offset=10").json()
    assert len(last["items"]) == 4
    assert len({item["id"] for item in page["items"] + last["items"]}) == 14
    filtered = client.get(f"tasks?account_id={second}&category=internship&needs_review=true").json()
    assert filtered["total"] == 1 and filtered["items"][0]["account_id"] == str(second)
    assert len(filtered["items"][0]["sources"]) == 2
    with client.app.state.session_factory.begin() as db:
        task = db.scalar(select(Task).where(Task.account_id == first))
        change = db.scalar(select(Extraction).where(
            Extraction.account_id == second, Extraction.resolution_reason == "CONFIRM_EXTENSION",
        ))
        with pytest.raises(LookupError):
            confirm_change(db, user_id=owner, account_id=first, task_id=task.id,
                           expected_version=1, extraction_id=change.id, deadline=date(2027, 5, 5))
    assert client.delete(f"accounts/{first}").status_code == 200
    assert counts(client) == (12, 11, 7, 7)


def test_task_list_reads_current_values_and_validates_filters(client):
    owner, account = inbox(client)
    sync(client, account)
    first = client.get("tasks").json()["items"][0]
    assert first["category"] == "assignment" and first["deadline_date"] == "2027-01-08"
    assert client.get("tasks?q=submit").json()["items"][0] == first
    assert client.get("tasks?needs_review=false").json()["items"] == [first]
    assert client.get("tasks?q=%25").json()["total"] == 0
    assert client.get("tasks?progress=completed").json()["total"] == 0
    with client.app.state.session_factory.begin() as db:
        confirm_change(db, user_id=owner, account_id=account, task_id=UUID(first["id"]),
                       expected_version=1, deadline=datetime(2027, 1, 10, 20, tzinfo=UTC))
    result = client.get("tasks?q=SYSTEMS&progress=open&sort=created").json()
    assert result["total"] == 1
    updated = result["items"][0]
    assert updated["version"] == 2 and updated["deadline_at"] == "2027-01-10T20:00:00Z"
    assert updated == client.get(f"tasks/{first['id']}").json()
    assert counts(client) == (12, 11, 7, 8)
    for invalid in ("sort=unknown", "offset=-1", "limit=101", "progress=bad", "category=bad"):
        assert client.get(f"tasks?{invalid}").status_code == 422


def test_evidence_is_scoped_expires_and_follows_account_deletion(client, client_factory, credentials):
    owner, account = inbox(client)
    sync(client, account)
    task, unrelated = client.get("tasks").json()["items"][:2]
    source = task["sources"][0]["id"]
    path = f"communications/{source}?task_id={task['id']}"
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["quotes"] and not data["expired"] and "body_excerpt" not in data
    assert client.get(f"communications/{source}?task_id={unrelated['id']}").status_code == 404
    other = client_factory(app=client.app)
    urls = [path, f"tasks/{task['id']}", f"tasks/{task['id']}/revisions"]
    assert all(other.get(url).status_code == 401 for url in urls)
    assert other.post("auth/register", json=credentials).status_code == 201
    assert all(other.get(url).status_code == 403 for url in urls)
    stranger = client_factory(app=client.app)
    inbox(stranger)
    assert all(stranger.get(url).status_code == 404 for url in urls)
    assert stranger.get(f"tasks?account_id={account}").json()["total"] == 0
    with client.app.state.session_factory.begin() as db:
        message = db.get(Communication, UUID(source))
        assert all(quote in message.body_excerpt for quote in data["quotes"])
        extraction = db.scalar(select(Extraction).where(Extraction.task_id == UUID(task["id"])))
        extraction.evidence_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    assert client.post(f"accounts/{account}/disconnect").status_code == 200
    assert client.get(path).json() == {**data, "quotes": [], "expired": True}
    assert client.get(urls[1]).status_code == 200
    assert client.delete(f"accounts/{account}").status_code == 200
    assert all(client.get(url).status_code == 404 for url in urls)


def test_database_rejects_wrong_task_evidence_and_invalid_dates(client):
    owner, account = inbox(client)
    sync(client, account)
    sessions = client.app.state.session_factory
    with pytest.raises(IntegrityError), sessions.begin() as db:
        first, second = db.scalars(select(TaskRevision).limit(2)).all()
        first.extraction_id = second.extraction_id
    with pytest.raises(IntegrityError), sessions.begin() as db:
        task = db.scalar(select(Task).where(Task.deadline_date.is_not(None)))
        task.deadline_at = datetime.now(UTC)
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.add(Task(user_id=owner, account_id=owner, kind="task", title="Wrong inbox",
                    deadline_state="absent"))


def test_failed_second_candidate_rolls_back_then_retries(client, monkeypatch):
    owner, account = inbox(client)
    service = client.app.state.sync_service
    lab = next(item for item in review_samples() if "Lab" in item.subject)
    lab = lab.model_copy(update={"source_account": account})
    batch = SyncBatch((lab,), "demo:25", "initial")
    monkeypatch.setattr(service.connectors.get("demo"), "batch", lambda *args, **kwargs: batch)
    original = task_store._save_candidate

    def interrupted(db, run, item, ordinal, result):
        if ordinal == 1:
            raise ValueError("private provider text")
        original(db, run, item, ordinal, result)

    monkeypatch.setattr(task_store, "_save_candidate", interrupted)
    sync(client, account)
    assert counts(client) == (1, 0, 0, 0)
    with service.sessions() as db:
        run = db.scalar(select(AIRun))
        assert run.status == "invalid_output" and run.error_code == "INVALID_EXTRACTION"
    monkeypatch.setattr(task_store, "_save_candidate", original)
    sync(client, account)
    assert counts(client) == (2, 2, 2, 2)
    with service.sessions.begin() as db:
        assert set(db.scalars(select(Extraction.ordinal))) == {0, 1}
        db.get(User, owner).demo_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    service.schedule(datetime.now(UTC))
    assert counts(client) == (0, 0, 0, 0)


def test_upgrade_populated_milestone_two_and_backfill(client):
    engine = client.app.state.engine
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as db:
        config.attributes["connection"] = db
        command.stamp(config, "head")
        command.downgrade(config, "0002_gmail_sync")
    _, account = inbox(client)
    sync(client, account)
    with engine.begin() as db:
        config.attributes["connection"] = db
        existing = db.scalar(select(func.count()).select_from(Communication))
        assert existing > 0
        command.upgrade(config, "head")
    sync(client, account)
    assert counts(client) == (12, 11, 7, 7)
    with engine.begin() as db:
        config.attributes["connection"] = db
        command.downgrade(config, "0002_gmail_sync")
        assert db.scalar(select(func.count()).select_from(Communication)) == existing
