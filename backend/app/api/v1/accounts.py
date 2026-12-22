"""Mailbox consent, sync and deletion for the signed-in student."""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.api.v1.auth import Database, get_current_user
from app.connectors import ConnectorError
from app.core.errors import ApiError
from app.db.models import Communication, ConnectedAccount, SyncRun, User
from app.services import auth
from app.services.gmail_consent import COOKIE_NAME, COOKIE_PATH, FLOW_SECONDS, PendingConsent
from app.services.mailbox_cleanup import delete_task_history
from app.services.manual_extraction import ExtractionState
from app.services.sync_runner import cancel_pending, enqueue, owned_account, utc

router = APIRouter(tags=["Connected accounts"])
Student = Annotated[User, Depends(get_current_user)]
Timestamp = Annotated[datetime, AfterValidator(utc)]
logger = logging.getLogger("adap")
RECONNECTABLE = ("disconnected", "needs_reconnect", "error")


class AuthorizeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID | None = None


class Authorization(BaseModel):
    authorization_url: str | None


class RunView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    account_id: UUID
    is_demo: bool
    status: str
    mode: str | None
    created_at: Timestamp
    started_at: Timestamp | None
    finished_at: Timestamp | None
    available_at: Timestamp
    retry_attempt: int
    seen_count: int
    imported_count: int
    duplicate_count: int
    failed_count: int
    truncated: bool
    error_code: str | None


class AccountView(BaseModel):
    id: UUID
    email: str
    provider: str
    is_demo: bool
    status: str
    last_synced_at: Timestamp | None
    coverage_start: Timestamp | None
    coverage_end: Timestamp | None
    message_count: int
    history: list[RunView]


class AccountsView(BaseModel):
    gmail_enabled: bool
    accounts: list[AccountView]


class MessageView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sender: str
    subject: str
    received_at: Timestamp
    snippet: str
    is_demo: bool
    extraction: ExtractionState | None = None


class MessagesView(BaseModel):
    items: list[MessageView]


class DisconnectView(BaseModel):
    revocation: Literal["revoked", "failed", "not_required"]


def _my_account(db: Database, user: Student, account_id: UUID, *, lock=False):
    account = owned_account(db, user.id, account_id, lock=lock)
    if account is None:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "This mailbox was not found.")
    return account


def _revoke_pending(account: ConnectedAccount, now: datetime) -> bool:
    return bool(account.revocation_pending_until and utc(account.revocation_pending_until) > now)


def _new_demo_account(db: Database, user: Student, interval: timedelta):
    # Serialize creation for this demo session so badge labels remain distinct.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    emails = set(db.scalars(select(ConnectedAccount.display_email).where(
        ConnectedAccount.user_id == user.id,
    )))
    for number in range(1, 4):
        email = f"student-{number}@demo.adap.example"
        if email not in emails:
            db.add(ConnectedAccount(
                user_id=user.id, provider="gmail", is_demo=True, display_email=email,
                mailbox_fingerprint=f"demo:{number}", status="active",
                next_sync_at=datetime.now(UTC) + interval,
            ))
            return
    raise ApiError(409, "DEMO_MAILBOX_LIMIT", "The demo supports three inboxes. Remove one to add another.")


@router.get("/accounts")
def list_accounts(request: Request, user: Student, db: Database) -> AccountsView:
    summaries = select(
        Communication.account_id, func.count(Communication.id).label("message_count"),
        func.min(Communication.received_at).label("coverage_start"),
        func.max(Communication.received_at).label("coverage_end"),
    ).where(Communication.user_id == user.id).group_by(Communication.account_id).subquery()
    ranked = select(
        SyncRun.id,
        func.row_number().over(partition_by=SyncRun.account_id, order_by=(
            SyncRun.available_at.desc(), SyncRun.id.desc(),
        )).label("row_number"),
    ).where(SyncRun.user_id == user.id).subquery()
    recent = select(SyncRun).join(ranked, ranked.c.id == SyncRun.id).where(
        SyncRun.user_id == user.id, ranked.c.row_number <= 6,
    ).subquery()
    run = aliased(SyncRun, recent)
    # Use one database snapshot so a completed run and its imported records always agree.
    rows = db.execute(select(
        ConnectedAccount, summaries.c.message_count, summaries.c.coverage_start,
        summaries.c.coverage_end, run,
    ).select_from(ConnectedAccount).outerjoin(
        summaries, summaries.c.account_id == ConnectedAccount.id,
    ).outerjoin(run, run.account_id == ConnectedAccount.id).where(
        ConnectedAccount.user_id == user.id,
    ).order_by(ConnectedAccount.created_at, ConnectedAccount.id, run.available_at.desc(), run.id.desc()))
    result: dict[UUID, AccountView] = {}
    for account, count, start, end, recent_run in rows:
        if account.id not in result:
            result[account.id] = AccountView(
                id=account.id, email=account.display_email, provider=account.provider,
                is_demo=account.is_demo, status=account.status, last_synced_at=account.last_synced_at,
                coverage_start=start, coverage_end=end, message_count=count or 0, history=[],
            )
        if recent_run is not None:
            result[account.id].history.append(RunView.model_validate(recent_run))
    return AccountsView(gmail_enabled=request.app.state.settings.gmail_enabled, accounts=list(result.values()))


@router.post("/accounts/gmail/authorize")
def authorize_gmail(request: Request, response: Response, user: Student, db: Database,
                    data: AuthorizeInput = AuthorizeInput()) -> Authorization:
    auth.limit_attempts(request)
    service = request.app.state.sync_service
    settings = request.app.state.settings
    if user.mode == "real" and not settings.gmail_enabled:
        raise ApiError(404, "GMAIL_DISABLED", "Live Gmail is not configured on this server.")
    account = None
    if data.account_id is not None:
        account = _my_account(db, user, data.account_id, lock=user.mode == "demo")
        if account.status not in RECONNECTABLE or _revoke_pending(account, datetime.now(UTC)):
            raise ApiError(409, "ACCOUNT_BUSY", "This mailbox does not need reconnecting yet.")
    if user.mode == "demo":
        if account is None:
            _new_demo_account(db, user, service.interval)
        else:
            account.status = "active"
            account.generation += 1
            account.next_sync_at = datetime.now(UTC) + service.interval
        db.commit()
        return Authorization(authorization_url=None)

    handle, flow = request.app.state.gmail_consent.start(
        user_id=user.id, authenticated_at=utc(user.authenticated_at),
        account_id=data.account_id, generation=account.generation if account else None,
        previous=request.cookies.get(COOKIE_NAME),
    )
    response.set_cookie(COOKIE_NAME, handle, path=COOKIE_PATH, max_age=FLOW_SECONDS,
                        secure=settings.cookie_secure, httponly=True, samesite="lax")
    return Authorization(authorization_url=request.app.state.gmail.authorize_url(flow.state, flow.challenge))


def _consent_redirect(request: Request, result: str) -> RedirectResponse:
    settings = request.app.state.settings
    response = RedirectResponse(f"{settings.frontend_origin}/accounts?gmail={result}", status_code=303)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=settings.cookie_secure, httponly=True)
    return response


def _same_session(user: User | None, flow: PendingConsent) -> bool:
    return bool(user and user.mode == "real" and user.id == flow.user_id and user.authenticated_at
                and utc(user.authenticated_at) == flow.authenticated_at)


def _callback_user(request: Request, db: Database) -> User | None:
    access = request.cookies.get(auth.ACCESS_COOKIE)
    if access:
        try:
            return auth.from_access(db, access)
        except ApiError:
            pass
    # Consent can outlast the access cookie. The callback may inspect an active
    # refresh session without consuming it. The browser still refreshes normally.
    refresh = request.cookies.get(auth.REFRESH_COOKIE)
    if refresh:
        return db.scalar(select(User).where(
            User.refresh_digest == auth.digest(refresh), User.refresh_expires_at > datetime.now(UTC),
            User.mode == "real",
        ))
    return None


@router.get("/accounts/gmail/callback")
def gmail_callback(request: Request, db: Database) -> RedirectResponse:
    settings = request.app.state.settings
    if not settings.gmail_enabled:
        return _consent_redirect(request, "failed")
    flow = request.app.state.gmail_consent.consume(
        request.cookies.get(COOKIE_NAME), request.query_params.get("state", ""),
    )
    code = request.query_params.get("code")
    if flow is None:
        return _consent_redirect(request, "expired")
    if not code or "error" in request.query_params:
        return _consent_redirect(request, "failed")
    if not _same_session(_callback_user(request, db), flow):
        return _consent_redirect(request, "expired")
    db.rollback()
    try:
        grant = request.app.state.gmail.exchange_code(code, flow.verifier)
    except ConnectorError:
        return _consent_redirect(request, "failed")
    keys = request.app.state.sync_service.keys
    fingerprint = keys.fingerprint(flow.user_id, grant.account_id)
    # The short external request ran outside a database transaction. Recheck
    # ownership and the same sign-in before writing any granted credential.
    owner = db.scalar(select(User).where(User.id == flow.user_id).with_for_update())
    if not _same_session(owner, flow):
        return _consent_redirect(request, "expired")
    existing = db.scalar(select(ConnectedAccount).where(
        ConnectedAccount.user_id == flow.user_id, ConnectedAccount.mailbox_fingerprint == fingerprint,
    ).with_for_update())
    now = datetime.now(UTC)
    if flow.account_id is None:
        if existing is not None:
            return _consent_redirect(request, "duplicate")
        # Store the address encrypted for key rotation. Only the masked value is public.
        local, _, domain = grant.email.partition("@")
        account = ConnectedAccount(
            id=uuid4(), user_id=flow.user_id, mailbox_fingerprint=fingerprint,
            display_email=f"{local[:1]}•••@{domain}"[:320], provider="gmail", is_demo=False,
            status="active",
        )
        db.add(account)
    else:
        if existing is None or existing.id != flow.account_id:
            return _consent_redirect(request, "wrong_mailbox")
        account = existing
        if account.generation != flow.generation or _revoke_pending(account, now):
            return _consent_redirect(request, "expired")
        cancel_pending(db, account, now)
        account.status = "active"
        account.generation += 1
    account.identity_ciphertext = keys.encrypt(account, "identity", grant.account_id)
    account.refresh_ciphertext = keys.encrypt(account, "refresh", grant.refresh_token)
    account.next_sync_at = now + request.app.state.sync_service.interval
    try:
        db.commit()
    except IntegrityError:
        return _consent_redirect(request, "duplicate")
    return _consent_redirect(request, "connected")


@router.post("/accounts/{account_id}/sync", status_code=202)
def sync_now(request: Request, account_id: UUID, user: Student, db: Database) -> RunView:
    account = _my_account(db, user, account_id, lock=True)
    if not account.is_demo and not request.app.state.settings.gmail_enabled:
        raise ApiError(404, "GMAIL_DISABLED", "Live Gmail is not configured on this server.")
    run = enqueue(db, account, datetime.now(UTC))
    db.commit()
    result = RunView.model_validate(run)
    request.app.state.job_runner.notify()
    return result


@router.get("/sync-runs/{run_id}")
def read_sync_run(run_id: UUID, user: Student, db: Database) -> RunView:
    run = db.scalar(select(SyncRun).where(SyncRun.user_id == user.id, SyncRun.id == run_id))
    if run is None:
        raise ApiError(404, "SYNC_RUN_NOT_FOUND", "This sync run was not found.")
    return RunView.model_validate(run)


@router.get("/communications/{communication_id}/gmail")
def open_gmail(communication_id: UUID, user: Student, db: Database) -> RedirectResponse:
    """Ask Google which mailbox to use. Never put our tokens or an email address in the URL."""
    message_id = db.scalar(select(Communication.external_message_id).join(ConnectedAccount).where(
        Communication.id == communication_id, Communication.user_id == user.id,
        Communication.is_demo.is_(False), ConnectedAccount.provider == "gmail",
    ))
    if user.mode != "real" or not message_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", message_id):
        raise ApiError(404, "SOURCE_UNAVAILABLE", "Gmail source unavailable.")
    # Gmail web links are best effort. A numeric mailbox slot varies between browsers.
    destination = f"https://mail.google.com/mail/#all/{message_id}"
    return RedirectResponse("https://accounts.google.com/AccountChooser?" +
                            urlencode({"continue": destination}), status_code=303)


@router.get("/accounts/{account_id}/communications")
def read_communications(
    account_id: UUID, request: Request, user: Student, db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> MessagesView:
    account = _my_account(db, user, account_id)
    messages = db.scalars(select(Communication).where(
        Communication.account_id == account_id, Communication.user_id == user.id,
    ).order_by(Communication.received_at.desc(), Communication.id.desc()).limit(limit).offset(offset)).all()
    states = {}
    if user.mode == "demo" and account.is_demo:
        states = request.app.state.demo_extractor.states(db, account, messages)
    items = [MessageView.model_validate(message) for message in messages]
    for item in items:
        item.extraction = states.get(item.id)
    return MessagesView(items=items)


@router.post("/communications/{communication_id}/extract")
def extract_notice(communication_id: UUID, request: Request, user: Student, db: Database) -> ExtractionState:
    if user.mode != "demo":
        raise ApiError(403, "DEMO_ONLY", "Extraction is available only for synthetic demo notices.")
    return request.app.state.demo_extractor.extract(db, user.id, communication_id)


def _remove(request: Request, account: ConnectedAccount, db: Database, *, purge: bool) -> DisconnectView:
    now = datetime.now(UTC)
    if _revoke_pending(account, now):
        raise ApiError(409, "ACCOUNT_BUSY", "Wait for this mailbox to finish disconnecting.")
    token, result = None, "not_required"
    if account.refresh_ciphertext is not None:
        try:
            token = request.app.state.sync_service.keys.decrypt(account, "refresh", account.refresh_ciphertext)
        except Exception:
            result = "failed"
    cancel_pending(db, account, now)
    account.generation += 1
    account_id, user_id, generation = account.id, account.user_id, account.generation
    account.status = "disconnected"
    account.refresh_ciphertext = None
    account.next_sync_at = None
    account.revocation_pending_until = now + timedelta(minutes=2) if token else None
    if purge:
        delete_task_history(db, [user_id], account_id)
        if token is None:
            db.delete(account)
        else:
            # Erase imports before calling Google so an interrupted revocation cannot retain mail.
            for record in (Communication, SyncRun):
                db.execute(delete(record).where(record.user_id == user_id, record.account_id == account_id))
            account.history_id = None
            account.last_synced_at = None
    db.commit()
    if token is not None:
        try:
            request.app.state.gmail.revoke(token)
            result = "revoked"
        except ConnectorError:
            logger.info("Gmail revocation was unavailable")
            result = "failed"
        account = owned_account(db, user_id, account_id, lock=True)
        if account is not None and account.generation == generation:
            if purge:
                db.delete(account)
            else:
                account.revocation_pending_until = None
            db.commit()
    return DisconnectView(revocation=result)


@router.post("/accounts/{account_id}/disconnect")
def disconnect(request: Request, account_id: UUID, user: Student, db: Database) -> DisconnectView:
    return _remove(request, _my_account(db, user, account_id, lock=True), db, purge=False)


@router.delete("/accounts/{account_id}")
def purge_account(request: Request, account_id: UUID, user: Student, db: Database) -> DisconnectView:
    account = _my_account(db, user, account_id, lock=True)
    if not account.is_demo and utc(user.authenticated_at) < datetime.now(UTC) - timedelta(minutes=10):
        raise ApiError(403, "REAUTH_REQUIRED", "Sign in again before deleting synced data.")
    return _remove(request, account, db, purge=True)
