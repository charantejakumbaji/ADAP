"""Exercise the real browser flow with fake responses at the two Google network boundaries."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest


@pytest.fixture
def google_client(client_factory, monkeypatch):
    client = client_factory(
        google_client_id="synthetic-id",
        google_client_secret="synthetic-only",
        google_redirect_uri="http://testserver/api/v1/auth/google/callback",
    )
    from app.services import google

    claims = {"sub": "demo-subject", "email": "oidc@example.org", "email_verified": True}

    def exchange(url, *, data, timeout):
        assert data["code"] == "example-code" and data["code_verifier"]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"id_token": "fake-token"})

    def verify(token, request, audience):
        assert token == "fake-token" and audience == "synthetic-id"
        return claims

    monkeypatch.setattr(google.httpx, "post", exchange)
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", verify)
    return client, claims


def start_sign_in(client, claims):
    response = client.get("auth/google/start")
    assert response.status_code == 303
    target = urlsplit(response.headers["location"])
    assert target.hostname == "accounts.google.com"
    params = parse_qs(target.query)
    scopes = set(params["scope"][0].split())
    assert {"openid", "email"} <= scopes <= {"openid", "email", "profile"}
    assert params["code_challenge_method"] == ["S256"]
    claims["nonce"] = params["nonce"][0]
    return {"code": "example-code", "state": params["state"][0]}


def test_verified_google_identity_can_sign_in(google_client):
    client, claims = google_client
    params = start_sign_in(client, claims)
    response = client.get("auth/google/callback", params=params)
    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost:5173/"
    assert "adap_google" not in client.cookies
    assert client.get("me").json()["email"] == claims["email"]


@pytest.mark.parametrize("failure", ["wrong_state", "wrong_nonce", "unverified", "email_collision"])
def test_invalid_google_login_does_not_grant_access(google_client, credentials, failure):
    client, claims = google_client
    if failure == "email_collision":
        assert client.post("auth/register", json=credentials).status_code == 201
        client.post("auth/logout")
        claims["email"] = credentials["email"]
    params = start_sign_in(client, claims)
    if failure == "wrong_state":
        params["state"] = "different"
    elif failure == "wrong_nonce":
        claims["nonce"] = "different"
    elif failure == "unverified":
        claims["email_verified"] = False

    response = client.get("auth/google/callback", params=params)
    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost:5173/login?error=google"
    assert "adap_google" not in client.cookies
    assert client.get("me").status_code == 401
