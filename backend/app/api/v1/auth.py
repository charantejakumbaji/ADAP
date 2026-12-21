"""Public sign-in routes and the session dependency for student-owned resources."""

from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import User
from app.db.session import get_db
from app.services import auth, google

router = APIRouter(tags=["Authentication"])
Database = Annotated[Session, Depends(get_db)]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class Registration(Credentials):
    password: SecretStr = Field(min_length=12, max_length=128)


class CurrentUser(BaseModel):
    id: UUID
    email: str | None
    mode: Literal["real", "demo"]
    profile_complete: bool
    csrf_token: str


def _public_user(user: User, access: str) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        mode=user.mode,
        profile_complete=user.profile_complete,
        csrf_token=auth.csrf_token(access),
    )


def get_current_user(request: Request, db: Database) -> User:
    access = request.cookies.get(auth.ACCESS_COOKIE)
    if not access:
        raise auth.unauthorized()
    user = auth.from_access(db, access)
    # A tab may still show another student's name after a sign-in elsewhere.
    # Validate the tab's session on reads when supplied, and always on writes.
    if request.method not in {"GET", "HEAD", "OPTIONS"} or "X-CSRF-Token" in request.headers:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not compare_digest(auth.csrf_token(access).encode(), supplied.encode()):
            raise ApiError(403, "CSRF_FAILED", "Reload the page and try again.")
    return user


@router.get("/auth/config")
def auth_config(request: Request) -> dict[str, bool]:
    settings = request.app.state.settings
    return {"google_enabled": settings.google_enabled, "demo_enabled": settings.demo_enabled}


@router.post("/auth/register", status_code=201)
def register(data: Registration, request: Request, response: Response, db: Database) -> CurrentUser:
    auth.limit_attempts(request)
    email = data.email.lower()
    user = auth.create_user(db, email, "password", email, data.password.get_secret_value())
    return _public_user(*auth.issue_session(db, request, response, user))


@router.post("/auth/login")
def login(data: Credentials, request: Request, response: Response, db: Database) -> CurrentUser:
    auth.limit_attempts(request)
    user = auth.password_login(db, data.email.lower(), data.password.get_secret_value())
    return _public_user(*auth.issue_session(db, request, response, user))


@router.post("/demo/sessions", status_code=201)
def demo(request: Request, response: Response, db: Database) -> CurrentUser:
    settings = request.app.state.settings
    if not settings.demo_enabled:
        raise ApiError(404, "DEMO_DISABLED", "Demo login is disabled.")
    auth.limit_attempts(request)
    user = auth.create_demo(db, settings.demo_ttl_hours)
    return _public_user(*auth.issue_session(db, request, response, user))


@router.get("/me")
def me(request: Request, user: Annotated[User, Depends(get_current_user)]) -> CurrentUser:
    return _public_user(user, request.cookies[auth.ACCESS_COOKIE])


# Refresh and logout must also work after the access cookie has expired.
# Both require the trusted origin and custom header enforced by app middleware.
@router.post("/auth/refresh")
def refresh(request: Request, response: Response, db: Database) -> CurrentUser:
    return _public_user(*auth.issue_session(db, request, response))


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Database) -> None:
    auth.revoke_session(db, request, response)


def _require_google(request: Request) -> None:
    if not request.app.state.settings.google_enabled:
        raise ApiError(404, "GOOGLE_DISABLED", "Google sign-in is unavailable.")


@router.get("/auth/google/start")
def start_google(request: Request) -> RedirectResponse:
    _require_google(request)
    auth.limit_attempts(request)
    return google.start(request)


@router.get("/auth/google/callback")
def google_callback(request: Request, db: Database) -> RedirectResponse:
    _require_google(request)
    return google.callback(request, db)
