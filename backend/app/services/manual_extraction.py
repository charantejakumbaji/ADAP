"""Explicit, single-message extraction from the student's synthetic inbox."""

from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import ExtractionError
from app.ai.config import AISettings, create_provider
from app.ai.groq import MODEL, GroqRequestError
from app.ai.review import review_draft
from app.ai.samples import MANUAL_NOTICES
from app.core.errors import ApiError
from app.db.models import AIRun, Communication, ConnectedAccount, Extraction, Task, User
from app.services.demo_extraction import demo_item
from app.services.sync_runner import utc
from app.services.task_store import save_candidates

STALE_AFTER = timedelta(minutes=2)
ERRORS = {
    "GROQ_CONFIG": "Check the server's Groq key and model permissions.",
    "GROQ_LIMIT": "Groq rate limit reached. Try again later.",
    "GROQ_TIMEOUT": "Groq took too long. Try again.",
    "GROQ_UNAVAILABLE": "Groq is temporarily unavailable. Try again.",
    "INVALID_EXTRACTION": "The response or its quotes could not be verified. Try again.",
    "INTERRUPTED": "Extraction was interrupted. Try again.",
}


class SavedTask(BaseModel):
    id: UUID
    title: str
    action: str | None
    needs_review: bool


class ExtractionState(BaseModel):
    status: Literal["ready", "running", "success", "failed", "unavailable"]
    provider: str
    model: str
    tasks: list[SavedTask] = []
    pending: int = 0
    rejected: int = 0
    error: str | None = None


def eligible(message: Communication) -> bool:
    return (message.is_demo and message.subject.startswith("[Demo] ")
            and MANUAL_NOTICES.get(message.subject[7:]) == message.body_excerpt)


def _runs(db: Session, account: ConnectedAccount, ids: list[UUID]) -> dict[UUID, AIRun]:
    rows = db.scalars(select(AIRun).where(
        AIRun.user_id == account.user_id, AIRun.account_id == account.id,
        AIRun.communication_id.in_(ids), AIRun.sync_run_id.is_(None),
    ).order_by(AIRun.started_at.desc(), AIRun.id))
    latest = {}
    for row in rows:
        latest.setdefault(row.communication_id, row)
    return latest


def _active(run: AIRun) -> bool:
    return run.status == "running" and utc(run.started_at) + STALE_AFTER > datetime.now(UTC)


class DemoExtractor:
    def __init__(self, settings: AISettings | None, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.provider = settings.ai_provider if settings else "unavailable"
        self.model = MODEL if self.provider == "groq" else "synthetic-fixtures"
        self._lock = Lock()
        self._calls = deque()

    @classmethod
    def configured(cls, testing: bool):
        if testing:
            return cls(AISettings(_env_file=None, ai_provider="mock", groq_api_key=""))
        try:
            return cls(AISettings())
        except ValidationError:
            # A malformed optional AI setting must not break login or inbox sync.
            return cls(None)

    def _limit_groq(self):
        # A single server key is shared by all temporary students in this pilot.
        with self._lock:
            now = monotonic()
            while self._calls and self._calls[0] <= now - 60:
                self._calls.popleft()
            if len(self._calls) >= 10:
                raise ApiError(429, "DEMO_LIMIT", "Demo request limit reached. Try again in a minute.")
            self._calls.append(now)

    def states(self, db: Session, account: ConnectedAccount,
               messages: list[Communication]) -> dict[UUID, ExtractionState]:
        ids = [m.id for m in messages if account.is_demo and eligible(m)]
        if not ids:
            return {}
        latest = _runs(db, account, ids)
        states = {}
        completed = {}
        for key in ids:
            run = latest.get(key)
            state = ExtractionState(status="ready", provider=self.provider, model=self.model)
            states[key] = state
            if run and run.status == "success":
                state.status = "success"
                state.provider, state.model = run.provider, run.model
                completed[run.id] = state
            elif run and _active(run):
                state.status = "running"
            elif account.status != "active":
                state.status, state.error = "unavailable", "Wait for sync or reconnect the demo inbox."
            elif not self.settings or (self.provider == "groq" and not self.settings.groq_api_key):
                state.status, state.error = "unavailable", "Check AI_PROVIDER and GROQ_API_KEY on the server."
            elif run:
                state.status = "failed"
                state.error = ERRORS.get(run.error_code, ERRORS["INTERRUPTED"])
        if completed:
            rows = db.execute(select(Extraction, Task).outerjoin(Task).where(
                Extraction.user_id == account.user_id, Extraction.account_id == account.id,
                Extraction.ai_run_id.in_(list(completed)),
            ).order_by(Extraction.ordinal))
            for extraction, task in rows:
                state = completed[extraction.ai_run_id]
                if task:
                    state.tasks.append(SavedTask(
                        id=task.id, title=task.title, action=task.action,
                        needs_review=bool(task.review_reasons) and task.notice_state == "active",
                    ))
                elif extraction.disposition == "pending":
                    state.pending += 1
                else:
                    state.rejected += 1
        return states

    def extract(self, db: Session, owner: UUID, message_id: UUID) -> ExtractionState:
        # Claim the message under the same inbox lock used by sync and deletion.
        account, message = _owned_notice(db, owner, message_id)
        latest = _runs(db, account, [message_id]).get(message_id)
        if latest and latest.status == "success":
            return self.states(db, account, [message])[message_id]
        if latest and _active(latest):
            raise ApiError(409, "IN_PROGRESS", "Extraction in progress. Refresh the inbox shortly.")
        if account.status != "active":
            raise ApiError(409, "INBOX_INACTIVE", "Wait for sync or reconnect the demo inbox.")
        if not self.settings:
            raise ApiError(503, "AI_CONFIG", "Check AI_PROVIDER on the server.")
        if latest and latest.status == "running":
            latest.status, latest.error_code = "failed", "INTERRUPTED"
            latest.finished_at = datetime.now(UTC)

        item = demo_item(message)
        generation = account.generation
        run = AIRun(
            user_id=owner, account_id=account.id, communication_id=message.id,
            provider=self.provider, model=self.model, schema_version="draft-batch-v1",
            prompt_version=self.provider + "-inbox-v1", status="running", started_at=datetime.now(UTC),
        )
        with httpx.Client(timeout=30, trust_env=False, transport=self.transport) as client:
            try:
                provider = create_provider(self.settings, client)
            except ExtractionError:
                raise ApiError(503, "AI_CONFIG", ERRORS["GROQ_CONFIG"]) from None
            if self.provider == "groq":
                self._limit_groq()
            db.add(run)
            db.commit()

            # Release the database connection while waiting for inference.
            started = monotonic()
            reviews = []
            failure = None
            try:
                drafts = provider.extract_many(item)
                reviews = [review_draft(item, draft) for draft in drafts]
            except GroqRequestError as exc:
                failure = exc.code
            except (ExtractionError, ValueError):
                failure = "INVALID_EXTRACTION"

        account, message = _owned_notice(db, owner, message_id)
        db.refresh(run)
        if run.status != "running":
            raise ApiError(409, "SUPERSEDED", "A newer attempt replaced this one. Refresh the inbox.")
        if account.generation != generation or account.status == "disconnected" or (
            message.content_hash != item.content_hash or message.account_id != item.source_account
        ):
            failure = "INTERRUPTED"
        if failure is None:
            try:
                save_candidates(db, run, item, reviews)
            except ValueError:
                failure = "INVALID_EXTRACTION"
        run.status = {"GROQ_TIMEOUT": "timeout", "INVALID_EXTRACTION": "invalid_output"}.get(
            failure, "failed" if failure else "success"
        )
        run.error_code = failure
        run.finished_at = datetime.now(UTC)
        run.duration_ms = int((monotonic() - started) * 1000)
        db.flush()
        result = self.states(db, account, [message])[message_id]
        db.commit()
        return result


def _owned_notice(db: Session, owner: UUID, message_id: UUID):
    row = db.execute(
        select(ConnectedAccount, Communication).join(Communication).join_from(ConnectedAccount, User)
        .where(
            ConnectedAccount.user_id == owner, ConnectedAccount.is_demo.is_(True),
            Communication.id == message_id, Communication.user_id == owner, Communication.is_demo.is_(True),
            User.mode == "demo", User.demo_expires_at > datetime.now(UTC),
        ).with_for_update(of=ConnectedAccount).execution_options(populate_existing=True)
    ).one_or_none()
    if not row or not eligible(row.Communication):
        raise ApiError(404, "NOTICE_UNAVAILABLE", "This demo notice is unavailable for extraction.")
    return row
