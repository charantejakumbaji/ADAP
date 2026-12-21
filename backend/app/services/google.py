"""Google OpenID Connect for sign-in only. No offline access or mailbox scopes."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import urlencode

import httpx
from fastapi import Request
from fastapi.responses import RedirectResponse
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.db.models import AuthIdentity, User
from app.services.auth import create_user, issue_session

FLOW_COOKIE = "adap_google"
FLOW_PATH = "/api/v1/auth/google"
FLOW_TTL = 600
_flow_lock = Lock()


@dataclass(frozen=True)
class PendingLogin:
    state: str
    nonce: str
    verifier: str
    expires_at: float


def start(request: Request) -> RedirectResponse:
    settings = request.app.state.settings
    flow_id = token_urlsafe(32)
    flow = PendingLogin(token_urlsafe(32), token_urlsafe(32), token_urlsafe(48), monotonic() + FLOW_TTL)
    with _flow_lock:
        pending = getattr(request.app.state, "google_flows", {})
        for key in list(pending):
            if pending[key].expires_at <= monotonic():
                del pending[key]
        pending[flow_id] = flow
        request.app.state.google_flows = pending

    challenge = urlsafe_b64encode(sha256(flow.verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode({
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": flow.state,
        "nonce": flow.nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    response = RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{query}", status_code=303)
    response.set_cookie(
        FLOW_COOKIE, flow_id, path=FLOW_PATH, max_age=FLOW_TTL,
        httponly=True, samesite="lax", secure=settings.cookie_secure,
    )
    return response


def fetch_google_claims(settings: Settings, code: str, verifier: str, nonce: str) -> dict:
    response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
        timeout=10,
    )
    response.raise_for_status()
    # Google's verifier checks signature, issuer, audience and token lifetime.
    claims = id_token.verify_oauth2_token(
        response.json()["id_token"], GoogleRequest(), audience=settings.google_client_id
    )
    if claims.get("nonce") != nonce or claims.get("azp", settings.google_client_id) != settings.google_client_id:
        raise ValueError("Unexpected Google sign-in response")
    return claims


def _google_user(db: Session, claims: dict) -> User:
    subject = claims.get("sub")
    if not isinstance(subject, str) or not 1 <= len(subject) <= 255 or claims.get("email_verified") is not True:
        raise ValueError("Unverified Google identity")
    email = TypeAdapter(EmailStr).validate_python(claims.get("email")).lower()
    identity = db.scalar(select(AuthIdentity).where(
        AuthIdentity.provider == "google", AuthIdentity.subject == subject
    ))
    if identity:
        return db.get(User, identity.user_id)
    # Never attach Google to an existing password account by matching email.
    # A duplicate email violates the user uniqueness constraint and fails closed.
    return create_user(db, email, "google", subject)


def callback(request: Request, db: Session) -> RedirectResponse:
    settings = request.app.state.settings
    origin = settings.frontend_origin.rstrip("/")
    response = RedirectResponse(f"{origin}/login?error=google", status_code=303)
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH, httponly=True, secure=settings.cookie_secure)
    response.headers["Referrer-Policy"] = "no-referrer"

    # Consume the browser-bound transaction atomically, even on a failed attempt.
    with _flow_lock:
        pending = getattr(request.app.state, "google_flows", {})
        flow = pending.pop(request.cookies.get(FLOW_COOKIE), None)
    code = request.query_params.get("code")
    state = request.query_params.get("state", "")
    if not flow or flow.expires_at <= monotonic() or not code or "error" in request.query_params:
        return response
    if not compare_digest(flow.state.encode(), state.encode()):
        return response
    try:
        claims = fetch_google_claims(settings, code, flow.verifier, flow.nonce)
        user = _google_user(db, claims)
    except (httpx.HTTPError, GoogleAuthError, ValueError, KeyError, TypeError, ApiError):
        # Do not expose the authorization code, tokens or provider errors.
        return response

    issue_session(db, request, response, user)
    response.headers["location"] = f"{origin}/"
    return response
