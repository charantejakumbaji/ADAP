"""Password identities and one active, revocable browser session per student."""

from collections import deque
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Request, Response
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import AuthIdentity, StudentProfile, User, UserPreference

ACCESS_COOKIE = "adap_access"
REFRESH_COOKIE = "adap_refresh"
_hasher = PasswordHasher()
_dummy_hash = _hasher.hash(token_urlsafe(32))
_attempts_lock = Lock()


def limit_attempts(request: Request) -> None:
    """Sliding window per client and endpoint for the single-process pilot."""
    settings = request.app.state.settings
    key = (request.client.host if request.client else "unknown", request.url.path)
    with _attempts_lock:
        now = monotonic()
        cutoff = now - settings.login_window_seconds
        buckets = getattr(request.app.state, "auth_attempts", {})
        request.app.state.auth_attempts = buckets
        # Remove idle clients instead of retaining an IP history.
        for client in list(buckets):
            if buckets[client][-1] <= cutoff:
                del buckets[client]
        attempts = buckets.setdefault(key, deque())
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if len(attempts) >= settings.login_attempts:
            raise ApiError(429, "RATE_LIMITED", "Too many attempts. Try again later.")
        attempts.append(now)


def create_user(db: Session, email: str, provider: str, subject: str, password: str | None = None) -> User:
    password_hash = _hasher.hash(password) if password is not None else None
    user = User(email=email)
    db.add(user)
    try:
        db.flush()
        db.add(UserPreference(user_id=user.id))
        db.add(AuthIdentity(
            user_id=user.id, provider=provider, subject=subject, password_hash=password_hash
        ))
        db.flush()
    except IntegrityError:
        # The database enforces uniqueness even for simultaneous registrations.
        db.rollback()
        raise ApiError(409, "EMAIL_IN_USE", "An account already uses that email.") from None
    return user


def password_login(db: Session, email: str, password: str) -> User:
    identity = db.scalar(select(AuthIdentity).where(
        AuthIdentity.provider == "password", AuthIdentity.subject == email
    ))
    # Perform one Argon2 verification for unknown email addresses too.
    stored = identity.password_hash if identity else _dummy_hash
    try:
        valid = _hasher.verify(stored, password)
    except VerificationError:
        valid = False
    if not valid or not identity:
        raise ApiError(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
    if _hasher.check_needs_rehash(stored):
        identity.password_hash = _hasher.hash(password)
    return db.get(User, identity.user_id)


def create_demo(db: Session, hours: int) -> User:
    now = datetime.now(UTC)
    db.execute(delete(User).where(User.mode == "demo", User.demo_expires_at <= now))
    user = User(mode="demo", demo_expires_at=now + timedelta(hours=hours))
    db.add(user)
    db.flush()
    db.add(UserPreference(user_id=user.id))
    user.profile = StudentProfile(
        user_id=user.id,
        college="Demo College of Engineering",
        department="IT",
        academic_year=3,
        cgpa=8.1,
        graduation_year=2027,
        skills=["Python", "SQL"],
        interests=["Web development", "Data analysis"],
        career_goals="Find a software engineering internship.",
        active_backlogs=None,
    )
    return user


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def csrf_token(access: str) -> str:
    return digest("csrf:" + access)


def unauthorized() -> ApiError:
    return ApiError(401, "UNAUTHORIZED", "Sign in to continue.")


def _active_user(now: datetime):
    return or_(User.mode == "real", User.demo_expires_at > now)


def from_access(db: Session, access: str) -> User:
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(
        User.access_digest == digest(access), User.access_expires_at > now, _active_user(now)
    ))
    if not user:
        raise unauthorized()
    return user


def issue_session(
    db: Session, request: Request, response: Response, user: User | None = None
) -> tuple[User, str]:
    """Sign in an authenticated user, or consume a refresh cookie exactly once."""
    settings = request.app.state.settings
    now = datetime.now(UTC)
    access, refresh = token_urlsafe(32), token_urlsafe(32)
    access_until = now + timedelta(minutes=settings.access_ttl_minutes)
    if user is None:
        previous = request.cookies.get(REFRESH_COOKIE)
        if not previous:
            raise unauthorized()
        # Conditional UPDATE prevents two concurrent requests using the same token.
        user = db.scalar(
            update(User)
            .where(User.refresh_digest == digest(previous), User.refresh_expires_at > now, _active_user(now))
            .values(access_digest=digest(access), refresh_digest=digest(refresh))
            .returning(User)
        )
        if not user:
            raise unauthorized()
    else:
        user.authenticated_at = now
        user.access_digest = digest(access)
        user.refresh_digest = digest(refresh)
        user.refresh_expires_at = now + timedelta(days=settings.refresh_ttl_days)
        if user.demo_expires_at:
            user.refresh_expires_at = min(user.refresh_expires_at, user.demo_expires_at)

    # SQLite returns naive UTC in tests. Rotation never extends the original lifetime.
    refresh_until = user.refresh_expires_at
    if refresh_until.tzinfo is None:
        refresh_until = refresh_until.replace(tzinfo=UTC)
    user.access_expires_at = min(access_until, refresh_until)
    db.commit()
    for key, token, expiry in (
        (ACCESS_COOKIE, access, user.access_expires_at),
        (REFRESH_COOKIE, refresh, refresh_until),
    ):
        response.set_cookie(
            key, token, httponly=True, secure=settings.cookie_secure, samesite="lax",
            max_age=max(1, int((expiry - now).total_seconds())),
        )
    return user, access


def revoke_session(db: Session, request: Request, response: Response) -> None:
    # The access cookie may already have expired by the time the user logs out.
    db.execute(
        update(User)
        .where(or_(
            User.access_digest == digest(request.cookies.get(ACCESS_COOKIE, "")),
            User.refresh_digest == digest(request.cookies.get(REFRESH_COOKIE, "")),
        ))
        .values(
            access_digest=None, refresh_digest=None, access_expires_at=None,
            refresh_expires_at=None, authenticated_at=None,
        )
    )
    db.commit()
    for key in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(key, httponly=True, secure=request.app.state.settings.cookie_secure)
