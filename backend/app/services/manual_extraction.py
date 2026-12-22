"""Extract one selected message from a student's own inbox."""

from collections import deque
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import ExtractionError, SuspiciousNotice
from app.ai.config import AISettings, create_provider
from app.ai.groq import MODEL, GroqRequestError
from app.ai.ollama import MAX_EXCERPT, MODEL as OLLAMA_MODEL, OllamaProvider, OllamaRequestError
from app.ai.review import review_draft
from app.ai.samples import MANUAL_NOTICES
from app.connectors import CommunicationItem
from app.core.errors import ApiError
from app.db.models import AIRun, Communication, ConnectedAccount, Extraction, Task, User
from app.services.demo_extraction import demo_item
from app.services.sync_runner import utc
from app.services.task_store import save_candidates

ERRORS = {
    "GROQ_CONFIG": "Check the server's Groq key and model permissions.",
    "GROQ_LIMIT": "Groq rate limit reached. Try again later.",
    "GROQ_TIMEOUT": "Groq took too long. Try again.",
    "GROQ_UNAVAILABLE": "Groq is temporarily unavailable. Try again.",
    "OLLAMA_MODEL": "Download qwen3:4b in Ollama and use the local model.",
    "OLLAMA_TIMEOUT": "Ollama took too long. Keep it open and try again.",
    "OLLAMA_UNAVAILABLE": "Start Ollama on the computer running FastAPI and try again.",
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
    minutes = 7 if run.provider == "ollama" else 2
    return run.status == "running" and utc(run.started_at) + timedelta(minutes=minutes) > datetime.now(UTC)


def _has_result(run: AIRun) -> bool:
    return run.status == "success" or (
        run.provider == "ollama" and run.error_code in {"UNTRUSTED_INSTRUCTIONS", "UNVERIFIED_DRAFT"}
    )


@contextmanager
def _local_capacity(slot):
    if not slot.acquire(blocking=False):
        raise ApiError(409, "OLLAMA_BUSY", "Ollama is extracting another message. Try again when it finishes.")
    try:
        yield
    finally:
        slot.release()


class ManualExtractor:
    def __init__(self, settings: AISettings | None, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.provider = settings.ai_provider if settings else "unavailable"
        self.model = MODEL if self.provider == "groq" else "synthetic-fixtures"
        self._lock = Lock()
        self._local_slot = Lock()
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

    def _availability_error(self, account: ConnectedAccount) -> str | None:
        if account.status != "active":
            return "Wait for sync or reconnect this inbox."
        if not account.is_demo:
            if not self.settings or not self.settings.gmail_local_extraction_enabled:
                return "Enable local Gmail extraction on the server."
        elif not self.settings or (self.provider == "groq" and not self.settings.groq_api_key):
            return "Check AI_PROVIDER and GROQ_API_KEY on the server."
        return None

    @staticmethod
    def _eligible(message: Communication) -> bool:
        return eligible(message) if message.is_demo else bool(message.body_excerpt.strip())

    def states(self, db: Session, account: ConnectedAccount,
               messages: list[Communication]) -> dict[UUID, ExtractionState]:
        ids = [m.id for m in messages if self._eligible(m)]
        if not ids:
            return {}
        latest = _runs(db, account, ids)
        states = {}
        completed = {}
        availability_error = self._availability_error(account)
        provider = self.provider if account.is_demo else "ollama"
        model = self.model if account.is_demo else OLLAMA_MODEL
        for key in ids:
            run = latest.get(key)
            if not run and not account.is_demo and (
                not self.settings or not self.settings.gmail_local_extraction_enabled
            ):
                continue
            state = ExtractionState(status="ready", provider=provider, model=model)
            states[key] = state
            if run and _has_result(run):
                state.status = "success"
                state.provider, state.model = run.provider, run.model
                completed[run.id] = state
            elif run and _active(run):
                state.status = "running"
            elif availability_error:
                state.status, state.error = "unavailable", availability_error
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
        if not self._eligible(message):
            raise ApiError(404, "NOTICE_UNAVAILABLE", "This notice has no text available for extraction.")
        latest = _runs(db, account, [message_id]).get(message_id)
        if latest and _has_result(latest):
            return self.states(db, account, [message])[message_id]
        if latest and _active(latest):
            raise ApiError(409, "IN_PROGRESS", "Extraction in progress. Refresh the inbox shortly.")
        if error := self._availability_error(account):
            if account.status != "active":
                raise ApiError(409, "INBOX_INACTIVE", error)
            raise ApiError(503, "AI_CONFIG", error)
        if latest and latest.status == "running":
            latest.status, latest.error_code = "failed", "INTERRUPTED"
            latest.finished_at = datetime.now(UTC)

        live = not account.is_demo
        item = _gmail_item(message) if live else demo_item(message)
        provider_name = "ollama" if live else self.provider
        model = OLLAMA_MODEL if live else self.model
        generation = account.generation
        run = AIRun(
            user_id=owner, account_id=account.id, communication_id=message.id,
            provider=provider_name, model=model, schema_version="draft-batch-v1",
            prompt_version=provider_name + "-inbox-v1", status="running", started_at=datetime.now(UTC),
        )
        with _local_capacity(self._local_slot) if live else nullcontext(), httpx.Client(
            timeout=30, trust_env=False, transport=self.transport,
        ) as client:
            try:
                provider = OllamaProvider(client) if live else create_provider(self.settings, client)
            except ExtractionError:
                raise ApiError(503, "AI_CONFIG", ERRORS["GROQ_CONFIG"]) from None
            if provider_name == "groq":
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
            except (GroqRequestError, OllamaRequestError) as exc:
                failure = exc.code
            except SuspiciousNotice:
                failure = "UNTRUSTED_INSTRUCTIONS" if live else "INVALID_EXTRACTION"
            except (ExtractionError, ValueError):
                failure = "UNVERIFIED_DRAFT" if live else "INVALID_EXTRACTION"

        account, message = _owned_notice(db, owner, message_id)
        db.refresh(run)
        if run.status != "running":
            raise ApiError(409, "SUPERSEDED", "A newer attempt replaced this one. Refresh the inbox.")
        if (account.generation != generation or account.status in {"disconnected", "needs_reconnect"}
                or message.content_hash != item.content_hash or not self._eligible(message)):
            failure = "INTERRUPTED"
        if failure is None:
            try:
                save_candidates(db, run, item, reviews)
            except ValueError:
                failure = "UNVERIFIED_DRAFT" if live else "INVALID_EXTRACTION"
        if failure in {"UNTRUSTED_INSTRUCTIONS", "UNVERIFIED_DRAFT"}:
            # Keep a source-only review item. Discard the model's unverified text.
            db.add(Extraction(
                user_id=owner, account_id=account.id, ai_run_id=run.id, ordinal=0,
                facts={}, evidence=[], evidence_expires_at=run.started_at + timedelta(hours=24),
                disposition="pending", resolution_reason=failure,
            ))
        run.status = {
            "GROQ_TIMEOUT": "timeout", "OLLAMA_TIMEOUT": "timeout", "INVALID_EXTRACTION": "invalid_output",
            "UNTRUSTED_INSTRUCTIONS": "blocked", "UNVERIFIED_DRAFT": "invalid_output",
        }.get(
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
            ConnectedAccount.user_id == owner, ConnectedAccount.is_demo == Communication.is_demo,
            Communication.id == message_id, Communication.user_id == owner,
            ((User.mode == "real") & ~Communication.is_demo & (ConnectedAccount.provider == "gmail"))
            | ((User.mode == "demo") & Communication.is_demo & (User.demo_expires_at > datetime.now(UTC))),
        ).with_for_update(of=ConnectedAccount).execution_options(populate_existing=True)
    ).one_or_none()
    if not row:
        raise ApiError(404, "NOTICE_UNAVAILABLE", "This notice is unavailable for extraction.")
    return row


def _gmail_item(message: Communication) -> CommunicationItem:
    return CommunicationItem(
        source_type="gmail", source_account=message.account_id, external_message_id=message.external_message_id,
        thread_id=message.thread_id, sender=message.sender, subject=message.subject,
        received_at=utc(message.received_at), snippet=message.snippet, body_excerpt=message.body_excerpt[:MAX_EXCERPT],
        links=(), attachments=(), content_hash=message.content_hash, is_demo=False,
    )
