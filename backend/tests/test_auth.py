from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select


def test_registration_sets_private_cookies_and_returns_current_user(client, credentials):
    response = client.post("auth/register", json=credentials)
    assert response.status_code == 201
    user = response.json()
    assert user["email"] == credentials["email"]
    assert user["mode"] == "real"
    assert user["profile_complete"] is False
    assert user["csrf_token"]
    assert client.get("me").json()["id"] == user["id"]
    assert "password" not in response.text

    for name in ("adap_access", "adap_refresh"):
        token = client.cookies[name]
        assert token and token not in response.text
        cookie = next(h for h in response.headers.get_list("set-cookie") if h.startswith(name + "="))
        assert "httponly" in cookie.lower()
        assert "samesite=" in cookie.lower()


def test_registration_stores_hashes_and_default_preferences(client, account, credentials):
    from app.db.models import AuthIdentity, User, UserPreference

    with client.app.state.session_factory() as session:
        user = session.get(User, UUID(account["id"]))
        identity = session.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user.id)).one()
        assert identity.password_hash.startswith("$argon2id$")
        assert credentials["password"] not in identity.password_hash
        assert user.access_digest and user.access_digest != client.cookies["adap_access"]
        assert user.refresh_digest and user.refresh_digest != client.cookies["adap_refresh"]
        assert session.get(UserPreference, user.id).timezone == "Asia/Kolkata"


def test_login_returns_same_student(client, credentials, account):
    client.post("auth/logout")
    response = client.post("auth/login", json=credentials)
    assert response.status_code == 200
    assert response.json()["id"] == account["id"]
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    assert client.get("me").json()["email"] == account["email"]


def test_duplicate_email_is_case_insensitive(client, credentials, account):
    duplicate = {**credentials, "email": credentials["email"].upper()}
    response = client.post("auth/register", json=duplicate)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_IN_USE"


def test_wrong_password_and_unknown_email_return_same_error(client, credentials, account):
    client.post("auth/logout")
    bad = client.post("auth/login", json={**credentials, "password": "Wrong-test-password!"})
    unknown = client.post("auth/login", json={**credentials, "email": "unknown@example.org"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert client.get("me").status_code == 401


def test_refresh_rotates_both_cookies_and_rejects_replay(client, account, client_factory):
    old = dict(client.cookies)
    client.cookies.delete("adap_access")
    assert client.get("me").status_code == 401
    refreshed = client.post("auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["id"] == account["id"]
    assert refreshed.json()["csrf_token"]
    client.headers["X-CSRF-Token"] = refreshed.json()["csrf_token"]
    for name in ("adap_access", "adap_refresh"):
        assert client.cookies[name] != old[name]

    stale = client_factory(app=client.app)
    stale.cookies.update(old)
    assert stale.get("me").status_code == 401
    assert stale.post("auth/refresh").status_code == 401
    assert client.get("me").status_code == 200


def test_logout_revokes_even_copied_cookies(client, account):
    old = dict(client.cookies)
    assert client.post("auth/logout").status_code == 204
    assert "adap_access" not in client.cookies
    assert "adap_refresh" not in client.cookies
    client.cookies.update(old)
    assert client.get("me").status_code == 401
    assert client.post("auth/refresh").status_code == 401
    assert client.post("auth/logout").status_code == 204


def test_server_rejects_expired_refresh_cookie(client, account):
    from app.db.models import User

    # Keep the browser cookies intact and expire the server-side session.
    with client.app.state.session_factory() as session:
        user = session.get(User, UUID(account["id"]))
        user.access_expires_at = user.refresh_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    assert client.get("me").status_code == 401
    assert client.post("auth/refresh").status_code == 401


def test_demo_session_works_without_google(client):
    assert client.get("auth/config").json() == {"demo_enabled": True, "google_enabled": False}
    response = client.post("demo/sessions")
    assert response.status_code == 201
    assert response.json()["mode"] == "demo"
    assert response.json()["email"] is None
    assert client.get("me").json()["id"] == response.json()["id"]
    assert client.get("me/profile").json()["active_backlogs"] is None
    assert client.get("auth/google/start").status_code == 404


def test_demo_can_be_disabled(client_factory):
    client = client_factory(demo_enabled=False)
    assert client.get("auth/config").json()["demo_enabled"] is False
    assert client.post("demo/sessions").status_code == 404
    assert not client.cookies


@pytest.mark.parametrize("headers", [{"Origin": "https://other.invalid"}, {"X-Requested-With": ""}])
def test_unsafe_auth_requests_rejected_before_login(client, credentials, headers):
    assert client.post("auth/register", headers=headers, json=credentials).status_code == 403
    assert not client.cookies


def test_password_validation_never_echoes_sensitive_input(client, credentials, caplog):
    short = "Secret!9"
    response = client.post("auth/register", json={**credentials, "password": short})
    assert response.status_code == 422
    assert response.json()["error"]["message"]
    for value in (short, credentials["email"]):
        assert value not in response.text
        assert value not in caplog.text


def test_login_attempts_are_limited(client_factory, credentials):
    client = client_factory(login_attempts=2)
    for _ in range(2):
        assert client.post("auth/login", json=credentials).status_code == 401
    blocked = client.post("auth/login", json=credentials)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
