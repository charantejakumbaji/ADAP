"""Accounts, worker and Google OAuth integration on temporary SQLite."""

from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError

from app.connectors.gmail import GMAIL_SCOPE
from app.core.config import Settings
from app.db.models import AIRun, Communication, ConnectedAccount, SyncRun, User
from app.services.mailbox_keys import MailboxKeys, rotate_keys

KEY_A = urlsafe_b64encode(b"A" * 32).decode()
KEY_B = urlsafe_b64encode(b"B" * 32).decode().rstrip("=")
OPTIONS = {
    "gmail_client_id": "synthetic-gmail-client",
    "gmail_client_secret": "synthetic-gmail-secret",
    "gmail_redirect_uri": "http://localhost:8000/api/v1/accounts/gmail/callback",
    "token_encryption_key": KEY_A,
    "mailbox_id_key": KEY_B,
}


@pytest.fixture
def live(client_factory, credentials):
    client = client_factory(**OPTIONS)
    session = client.post("auth/register", json=credentials).json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    return client


class GoogleStub:
    """All outbound Google requests are handled locally."""

    def __init__(self, client):
        client.app.state.gmail.transport = httpx.MockTransport(self._respond)
        self.mailboxes = {"alpha": "alpha.student@example.org", "beta": "beta.student@example.org"}
        self.refresh_error = None
        self.message_failures = set()
        self.initial_ids = ["msg-original"]
        self.history_ids = ["msg-new", "msg-original"]
        self.revoke_result = 200
        self.revoked = []
        self.requests = []
        self.on_revoke = None

    def _respond(self, request):
        path = request.url.path
        self.requests.append(path)
        if request.url.host == "oauth2.googleapis.com":
            form = parse_qs(request.content.decode())
            if path == "/token" and form["grant_type"] == ["authorization_code"]:
                assert form["code_verifier"]
                code = form["code"][0]
                return httpx.Response(200, json={
                    "access_token": code, "refresh_token": f"refresh-{code}",
                    "token_type": "Bearer", "scope": GMAIL_SCOPE,
                })
            if path == "/revoke":
                self.revoked.append(form["token"][0])
                if self.on_revoke:
                    self.on_revoke()
                return httpx.Response(self.revoke_result, json={})
            assert form["grant_type"] == ["refresh_token"]
            if self.refresh_error == "invalid_grant":
                return httpx.Response(400, json={"error": "invalid_grant"})
            if self.refresh_error:
                return httpx.Response(self.refresh_error, json={})
            return httpx.Response(200, json={"access_token": "sync", "token_type": "Bearer"})

        assert request.url.host == "gmail.googleapis.com"
        if path.endswith("/profile"):
            if request.url.params["fields"] == "emailAddress":
                access = request.headers["Authorization"].removeprefix("Bearer ")
                return httpx.Response(200, json={"emailAddress": self.mailboxes[access]})
            return httpx.Response(200, json={"historyId": "100"})
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": msg} for msg in self.initial_ids]})
        if path.endswith("/history"):
            return httpx.Response(200, json={
                "historyId": "200", "history": [{"id": "150", "messagesAdded": [
                    {"message": {"id": msg}} for msg in self.history_ids
                ]}],
            })
        assert "/messages/" in path
        msg = path.rsplit("/", 1)[-1]
        if msg in self.message_failures:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={
            "id": msg, "threadId": f"thread-{msg}", "labelIds": ["INBOX"],
            "internalDate": str(int(datetime.now(UTC).timestamp() * 1000)),
            "snippet": f"Synthetic record {msg}",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "Subject", "value": msg}],
                "body": {"data": urlsafe_b64encode(b"Private text " * 300).decode()},
            },
        })


def _begin(client, account_id=None):
    data = {"account_id": account_id} if account_id else {}
    response = client.post("accounts/gmail/authorize", json=data)
    assert response.status_code == 200
    url = urlsplit(response.json()["authorization_url"])
    assert url.netloc == "accounts.google.com"
    return parse_qs(url.query)["state"][0]


def _callback(client, state, code="alpha"):
    response = client.get("accounts/gmail/callback", params={"state": state, "code": code})
    assert response.status_code == 303
    return parse_qs(urlsplit(response.headers["location"]).query)["gmail"][0]


def _accounts(client):
    response = client.get("accounts")
    assert response.status_code == 200, response.text
    return response.json()["accounts"]


def _queue(client, account_id):
    response = client.post(f"accounts/{account_id}/sync")
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _run(client, run_id):
    return client.get(f"sync-runs/{run_id}").json()


def test_consent_rejects_wrong_state_and_replay(live):
    google = GoogleStub(live)
    state = _begin(live)
    assert _callback(live, "mismatched") == "expired"
    assert _callback(live, state) == "expired"
    assert google.requests == []
    assert _accounts(live) == []


def test_consent_bound_to_original_session_even_on_same_browser(live, credentials):
    google = GoogleStub(live)
    state = _begin(live)
    assert live.post("auth/logout").status_code == 204
    other = live.post("auth/register", json={**credentials, "email": "other@example.org"}).json()
    live.headers["X-CSRF-Token"] = other["csrf_token"]
    assert _callback(live, state) == "expired"
    assert google.requests == []
    assert _accounts(live) == []


def test_multiple_mailboxes_duplicate_prevention_and_encrypted_storage(live):
    google = GoogleStub(live)
    state = _begin(live)
    live.cookies.delete("adap_access")
    assert _callback(live, state) == "connected"
    renewed = live.post("auth/refresh").json()
    live.headers["X-CSRF-Token"] = renewed["csrf_token"]
    assert _callback(live, _begin(live), "beta") == "connected"
    assert _callback(live, _begin(live), "alpha") == "duplicate"
    response = live.get("accounts")
    accounts = response.json()["accounts"]
    assert len(accounts) == 2 and len({row["id"] for row in accounts}) == 2
    assert all(row["email"].endswith("@example.org") for row in accounts)
    assert "alpha.student" not in response.text and "refresh-alpha" not in response.text
    assert google.revoked == []

    keys = live.app.state.sync_service.keys
    with live.app.state.session_factory() as db:
        rows = db.scalars(select(ConnectedAccount)).all()
        assert len(rows) == 2
        first, second = rows
        refresh = keys.decrypt(first, "refresh", first.refresh_ciphertext)
        assert refresh in ("refresh-alpha", "refresh-beta")
        assert refresh.encode() not in first.refresh_ciphertext
        assert b"@example.org" not in first.identity_ciphertext
        from cryptography.exceptions import InvalidTag
        with pytest.raises(InvalidTag):
            keys.decrypt(second, "refresh", first.refresh_ciphertext)


def test_live_sync_initial_incremental_and_deduplication(live):
    GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    first_run = _queue(live, account_id)
    assert _queue(live, account_id) == first_run
    service = live.app.state.sync_service
    assert service.run_one()
    assert _run(live, first_run)["imported_count"] == 1
    second_run = _queue(live, account_id)
    assert service.run_one()
    result = _run(live, second_run)
    assert result["mode"] == "incremental"
    assert result["duplicate_count"] == result["imported_count"] == 1
    assert _accounts(live)[0]["coverage_start"]
    rows = live.get(f"accounts/{account_id}/communications").json()["items"]
    assert len(rows) == 2 and not any(row["is_demo"] for row in rows)
    assert "body_excerpt" not in rows[0]
    with live.app.state.session_factory() as db:
        assert all(len(row.body_excerpt) <= 2000 for row in db.scalars(select(Communication)))
        assert db.get(ConnectedAccount, UUID(account_id)).history_id == "200"
        assert db.scalar(select(func.count()).select_from(AIRun)) == 0


def test_partial_sync_retains_rows_then_retries_with_exponential_delay(live):
    google = GoogleStub(live)
    google.initial_ids = ["msg-safe", "msg-failure"]
    google.message_failures = {"msg-failure"}
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    initial = _queue(live, account_id)
    service = live.app.state.sync_service
    assert service.run_one()
    result = _run(live, initial)
    assert (result["status"], result["imported_count"], result["failed_count"]) == ("partial", 1, 1)
    assert _accounts(live)[0]["message_count"] == 1

    def start_retry(attempt, delay_seconds):
        with live.app.state.session_factory.begin() as db:
            row = db.scalar(select(SyncRun).where(SyncRun.status == "queued"))
            assert row.retry_attempt == attempt
            delta = (row.available_at.replace(tzinfo=UTC) - datetime.now(UTC)).total_seconds()
            assert delay_seconds - 3 <= delta <= delay_seconds
            row.available_at = datetime.now(UTC) - timedelta(seconds=1)
            return str(row.id)

    retry = start_retry(1, 15)
    google.refresh_error = 429
    assert service.run_one()
    assert _run(live, retry)["status"] == "failed"
    final = start_retry(2, 30)
    google.refresh_error = None
    google.message_failures.clear()
    assert service.run_one()
    assert _run(live, final)["duplicate_count"] == 1
    assert _accounts(live)[0]["message_count"] == 2


def test_revoked_access_needs_reconnect_and_uses_same_mailbox(live):
    google = GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    google.refresh_error = "invalid_grant"
    run_id = _queue(live, account_id)
    assert live.app.state.sync_service.run_one()
    assert _run(live, run_id)["error_code"] == "INVALID_GRANT"
    assert _accounts(live)[0]["status"] == "needs_reconnect"
    with live.app.state.session_factory() as db:
        account = db.get(ConnectedAccount, UUID(account_id))
        assert account.refresh_ciphertext is None and account.next_sync_at is None
    assert live.post(f"accounts/{account_id}/sync").status_code == 409
    assert _callback(live, _begin(live, account_id), "beta") == "wrong_mailbox"
    assert _callback(live, _begin(live, account_id), "alpha") == "connected"
    assert _accounts(live)[0]["status"] == "active"


def test_sync_write_failure_can_retry_without_advancing_the_cursor(live, monkeypatch):
    GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    run_id = _queue(live, account_id)
    service = live.app.state.sync_service

    def unavailable(*_args):
        raise OperationalError(None, None, Exception("synthetic DB interruption"))

    monkeypatch.setattr(service, "_persist_batch", unavailable)
    assert service.run_one()
    assert _run(live, run_id)["error_code"] == "SYNC_STORAGE_UNAVAILABLE"
    with service.sessions() as db:
        assert db.get(ConnectedAccount, UUID(account_id)).history_id is None
        assert db.scalar(select(SyncRun).where(SyncRun.status == "queued")).retry_attempt == 1


@pytest.mark.parametrize("revocation_http_status,expected", [(200, "revoked"), (503, "failed")])
def test_disconnect_revokes_and_clears_credentials_then_purge_removes_data(
    live, revocation_http_status, expected,
):
    google = GoogleStub(live)
    google.revoke_result = revocation_http_status
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    first_run = _queue(live, account_id)
    assert live.app.state.sync_service.run_one()
    queued = _queue(live, account_id)
    result = live.post(f"accounts/{account_id}/disconnect")
    assert result.json() == {"revocation": expected}
    assert google.revoked == ["refresh-alpha"]
    retained = _accounts(live)[0]
    assert retained["status"] == "disconnected" and retained["message_count"] == 1
    assert _run(live, queued)["status"] == "canceled"
    with live.app.state.session_factory() as db:
        assert db.get(ConnectedAccount, UUID(account_id)).refresh_ciphertext is None
    assert live.delete(f"accounts/{account_id}").json() == {"revocation": "not_required"}
    assert _accounts(live) == []
    assert live.get(f"sync-runs/{first_run}").status_code == 404
    with live.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Communication)) == 0


def test_direct_purge_erases_messages_before_the_network_revocation(live):
    google = GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    account_id = _accounts(live)[0]["id"]
    _queue(live, account_id)
    assert live.app.state.sync_service.run_one()
    assert _accounts(live)[0]["message_count"] == 1

    def check_local_erasure():
        with live.app.state.session_factory() as db:
            assert db.scalar(select(func.count()).select_from(Communication)) == 0
            assert db.scalar(select(func.count()).select_from(SyncRun)) == 0
            assert db.get(ConnectedAccount, UUID(account_id)).refresh_ciphertext is None

    google.on_revoke = check_local_erasure
    assert live.delete(f"accounts/{account_id}").json() == {"revocation": "revoked"}
    assert _accounts(live) == []


def test_demo_worker_flow_and_per_user_isolation(client, client_factory, credentials):
    demo = client.post("demo/sessions").json()
    client.headers["X-CSRF-Token"] = demo["csrf_token"]
    assert client.get("accounts").json() == {"gmail_enabled": False, "accounts": []}
    assert client.post("accounts/gmail/authorize", json={}).json() == {"authorization_url": None}
    account_id = _accounts(client)[0]["id"]
    run = _queue(client, account_id)
    assert client.app.state.sync_service.run_one()
    messages = client.get(f"accounts/{account_id}/communications").json()["items"]
    assert len(messages) >= 20 and all(row["is_demo"] for row in messages)
    assert _run(client, run)["is_demo"] is True

    other = client_factory(app=client.app)
    other_session = other.post("auth/register", json=credentials).json()
    other.headers["X-CSRF-Token"] = other_session["csrf_token"]
    assert _accounts(other) == []
    assert other.get(f"accounts/{account_id}/communications").status_code == 404
    assert other.get(f"sync-runs/{run}").status_code == 404
    assert other.post(f"accounts/{account_id}/sync").status_code == 404
    assert other.post(f"accounts/{account_id}/disconnect").status_code == 404
    assert other.delete(f"accounts/{account_id}").status_code == 404
    assert _accounts(client)[0]["message_count"] == len(messages)

    with client.app.state.session_factory.begin() as db:
        db.execute(update(User).where(User.id == UUID(demo["id"])).values(
            demo_expires_at=datetime.now(UTC) - timedelta(seconds=1),
        ))
    client.app.state.sync_service.schedule(datetime.now(UTC))
    assert client.get("accounts").status_code == 401
    with client.app.state.session_factory() as db:
        assert db.get(ConnectedAccount, UUID(account_id)) is None
        assert db.get(SyncRun, UUID(run)) is None
        assert db.scalar(select(func.count()).select_from(Communication)) == 0


def test_offline_key_rotation_preserves_mailbox_link(live):
    GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    account_id = UUID(_accounts(live)[0]["id"])
    service = live.app.state.sync_service
    new_keys = MailboxKeys(b"C" * 32, b"D" * 32)
    with service.sessions.begin() as db:
        row = db.get(ConnectedAccount, account_id)
        old_fingerprint = row.mailbox_fingerprint
        assert rotate_keys(db, service.keys, new_keys) == 1
        assert row.mailbox_fingerprint != old_fingerprint
        assert new_keys.decrypt(row, "refresh", row.refresh_ciphertext) == "refresh-alpha"
    service.keys = new_keys
    assert _callback(live, _begin(live)) == "duplicate"


@pytest.mark.parametrize("field,name", [
    ("token_encryption_key", "TOKEN_ENCRYPTION_KEY"),
    ("mailbox_id_key", "MAILBOX_ID_KEY"),
])
def test_rejects_invalid_keys_only_when_live_gmail_enabled(field, name):
    with pytest.raises(ValueError, match=name) as error:
        Settings(_env_file=None, **{**OPTIONS, field: "sensitive-invalid-key"})
    assert "sensitive-invalid-key" not in str(error.value)
    assert not Settings(_env_file=None, **{field: "not-needed-in-demo"}).gmail_enabled


def test_gmail_source_redirect_is_owned_and_uses_a_fixed_destination(live, client_factory):
    GoogleStub(live)
    assert _callback(live, _begin(live)) == "connected"
    mailbox = _accounts(live)[0]["id"]
    _queue(live, mailbox)
    assert live.app.state.sync_service.run_one()
    message = live.get(f"accounts/{mailbox}/communications").json()["items"][0]
    path = f"communications/{message['id']}/gmail"
    response = live.get(path)
    assert response.status_code == 303
    chooser = urlsplit(response.headers["location"])
    assert chooser.scheme == "https" and chooser.netloc == "accounts.google.com"
    assert parse_qs(chooser.query) == {"continue": ["https://mail.google.com/mail/#all/msg-original"]}
    assert response.headers["referrer-policy"] == "no-referrer"
    other = client_factory(app=live.app)
    assert other.get(path).status_code == 401
    other.post("demo/sessions")
    assert other.get(path).status_code == 404
    with live.app.state.session_factory.begin() as db:
        db.get(Communication, UUID(message["id"])).external_message_id = "https://untrusted.invalid"
    assert live.get(path).status_code == 404
