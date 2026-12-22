"""Durable per-mailbox jobs and a small in-process scheduler for the pilot."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.connectors import ConnectorError, ConnectorRegistry, ReconnectRequired, RetryableConnectorError, SyncBatch
from app.core.config import Settings
from app.core.errors import ApiError
from app.db.models import Communication, ConnectedAccount, SyncRun, User
from app.services.mailbox_cleanup import expire_demo_users
from app.services.mailbox_keys import MailboxKeys
from app.services.task_store import save_demo_imports

logger = logging.getLogger("adap")
PENDING = ("queued", "running")
RETRY_DELAYS = (15, 30, 60)
STALE_AFTER = timedelta(hours=2)


def utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def owned_account(db: Session, user_id: UUID, account_id: UUID, *, lock=False):
    query = select(ConnectedAccount).where(
        ConnectedAccount.user_id == user_id, ConnectedAccount.id == account_id
    )
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def enqueue(db: Session, account: ConnectedAccount, now: datetime) -> SyncRun:
    """Caller holds the account lock. The pending-job index also enforces exclusivity."""
    pending = db.scalar(select(SyncRun).where(
        SyncRun.account_id == account.id, SyncRun.user_id == account.user_id,
        SyncRun.status.in_(PENDING),
    ))
    if pending is not None:
        return pending
    if account.status in ("disconnected", "needs_reconnect"):
        raise ApiError(409, "RECONNECT_REQUIRED", "Reconnect this mailbox before syncing.")
    run = SyncRun(
        account_id=account.id, user_id=account.user_id, is_demo=account.is_demo,
        status="queued", available_at=now,
    )
    account.status = "syncing"
    account.next_sync_at = None
    db.add(run)
    db.flush()
    return run


def cancel_pending(db: Session, account: ConnectedAccount, now: datetime):
    db.execute(update(SyncRun).where(
        SyncRun.account_id == account.id, SyncRun.user_id == account.user_id,
        SyncRun.status.in_(PENDING),
    ).values(status="canceled", finished_at=now, error_code="CONNECTION_CHANGED"))


@dataclass(frozen=True)
class Job:
    run_id: UUID
    account_id: UUID
    user_id: UUID
    source: str
    history_id: str | None
    generation: int
    refresh_token: str | None = field(repr=False)


class SyncService:
    def __init__(self, sessions: sessionmaker, settings: Settings, connectors: ConnectorRegistry,
                 keys: MailboxKeys | None):
        self.sessions = sessions
        self.settings = settings
        self.connectors = connectors
        self.keys = keys
        self.interval = timedelta(minutes=settings.sync_interval_minutes)

    def schedule(self, now: datetime) -> None:
        with self.sessions.begin() as db:
            expire_demo_users(db, now)
            stale = db.execute(select(SyncRun.user_id, SyncRun.account_id).where(
                SyncRun.status == "running", SyncRun.started_at < now - STALE_AFTER,
            )).all()
            candidates = db.execute(select(ConnectedAccount.user_id, ConnectedAccount.id).where(
                ConnectedAccount.next_sync_at <= now, ConnectedAccount.status.in_(("active", "error")),
                or_(ConnectedAccount.is_demo.is_(True), self.settings.gmail_enabled),
            ).order_by(ConnectedAccount.next_sync_at).limit(16)).all()
        for user_id, account_id in stale:
            self._recover_stale(user_id, account_id, now)
        for user_id, account_id in candidates:
            with self.sessions.begin() as db:
                account = owned_account(db, user_id, account_id, lock=True)
                if (account and account.status in ("active", "error") and account.next_sync_at
                        and utc(account.next_sync_at) <= now):
                    enqueue(db, account, now)

    def _recover_stale(self, user_id: UUID, account_id: UUID, now: datetime):
        with self.sessions.begin() as db:
            account = owned_account(db, user_id, account_id, lock=True)
            if account is None:
                return
            outdated = db.execute(update(SyncRun).where(
                SyncRun.user_id == user_id, SyncRun.account_id == account_id,
                SyncRun.status == "running", SyncRun.started_at < now - STALE_AFTER,
            ).values(status="failed", error_code="WORKER_INTERRUPTED", finished_at=now))
            if outdated.rowcount:
                account.status = "error"
                account.next_sync_at = now

    def _claim(self, now: datetime) -> Job | None:
        with self.sessions.begin() as db:
            candidate = db.execute(select(SyncRun.id, SyncRun.user_id, SyncRun.account_id).join(
                User, User.id == SyncRun.user_id,
            ).where(
                SyncRun.status == "queued", SyncRun.available_at <= now,
                or_(SyncRun.is_demo.is_(True), self.settings.gmail_enabled),
                or_(User.mode == "real", User.demo_expires_at > now),
            ).order_by(SyncRun.available_at, SyncRun.id).limit(1)).first()
            if candidate is None:
                return None
            run_id, user_id, account_id = candidate
            account = owned_account(db, user_id, account_id, lock=True)
            if account is None or account.status != "syncing":
                return None
            changed = db.execute(update(SyncRun).where(
                SyncRun.id == run_id, SyncRun.status == "queued",
            ).values(status="running", started_at=now))
            if not changed.rowcount:
                return None
            token = None
            if account.refresh_ciphertext is not None:
                try:
                    token = self.keys.decrypt(account, "refresh", account.refresh_ciphertext)
                except Exception:
                    # Keep ciphertext for offline key recovery when the wrong key is configured.
                    run = db.get(SyncRun, run_id)
                    run.status, run.error_code, run.finished_at = "failed", "CREDENTIAL_UNAVAILABLE", now
                    account.status, account.next_sync_at = "error", None
                    return None
            return Job(run_id, account_id, user_id, "demo" if account.is_demo else account.provider,
                       account.history_id, account.generation, token)

    def run_one(self) -> bool:
        job = self._claim(datetime.now(UTC))
        if job is None:
            return False
        batch, failure = None, None
        try:
            batch = self.connectors.get(job.source).batch(
                job.refresh_token, job.history_id, source_account=job.account_id,
                lookback_days=self.settings.gmail_lookback_days,
                message_cap=self.settings.gmail_message_cap,
                excerpt_chars=self.settings.gmail_excerpt_chars,
                include_promotions=self.settings.gmail_include_promotions,
                include_social=self.settings.gmail_include_social,
            )
        except ConnectorError as exc:
            failure = exc
        except Exception as exc:
            logger.warning("Sync failed (%s)", type(exc).__name__)
            failure = ConnectorError("SYNC_FAILED")
        try:
            self._finish(job, batch, failure)
        except SQLAlchemyError as exc:
            logger.warning("Sync result could not be saved (%s)", type(exc).__name__)
            # The failed transaction and cursor are rolled back. If the database
            # is reachable again, record this attempt and queue a fresh import.
            self._finish(job, None, RetryableConnectorError("SYNC_STORAGE_UNAVAILABLE"))
        return True

    def _finish(self, job: Job, batch: SyncBatch | None, failure: ConnectorError | None):
        now = datetime.now(UTC)
        with self.sessions.begin() as db:
            account = owned_account(db, job.user_id, job.account_id, lock=True)
            run = db.scalar(select(SyncRun).where(
                SyncRun.id == job.run_id, SyncRun.user_id == job.user_id,
                SyncRun.account_id == job.account_id, SyncRun.status == "running",
            ))
            if (account is None or run is None or account.generation != job.generation
                    or account.status != "syncing"):
                return
            if account.is_demo:
                owner = db.get(User, job.user_id)
                if owner is None or utc(owner.demo_expires_at) <= now:
                    return
            run.finished_at = now
            account.next_sync_at = now + self.interval
            if batch is not None:
                self._persist_batch(db, account, run, batch)
                run.status = "partial" if batch.failed_count else "succeeded"
                run.error_code = batch.error_code
                # The connector returns the old cursor for failures that can be retried.
                account.history_id = batch.history_id or account.history_id
                if not batch.failed_count:
                    account.last_synced_at = now
                    account.status = "active"
                    return
                retryable = batch.retryable
            else:
                run.status = "failed"
                run.error_code = failure.code
                if isinstance(failure, ReconnectRequired):
                    account.status = "needs_reconnect"
                    account.refresh_ciphertext = None
                    account.next_sync_at = None
                    return
                retryable = failure.retryable
            if retryable and run.retry_attempt < len(RETRY_DELAYS):
                retry = SyncRun(
                    account_id=account.id, user_id=account.user_id, is_demo=account.is_demo,
                    status="queued", available_at=now + timedelta(seconds=RETRY_DELAYS[run.retry_attempt]),
                    retry_attempt=run.retry_attempt + 1,
                )
                account.next_sync_at = None
                # Release the partial unique index entry before inserting the retry.
                db.flush()
                db.add(retry)
            else:
                account.status = "error"

    @staticmethod
    def _persist_batch(db: Session, account: ConnectedAccount, run: SyncRun, batch: SyncBatch):
        run.mode, run.truncated = batch.mode, batch.truncated
        run.seen_count, run.failed_count = batch.seen_count, batch.failed_count
        existing = set(db.scalars(select(Communication.external_message_id).where(
            Communication.user_id == account.user_id, Communication.account_id == account.id,
            Communication.external_message_id.in_([item.external_message_id for item in batch.items]),
        )).all())
        for item in batch.items:
            if item.external_message_id in existing:
                run.duplicate_count += 1
                continue
            expected_source = "demo" if account.is_demo else account.provider
            if (item.source_account != account.id or item.is_demo != account.is_demo
                    or item.source_type != expected_source):
                raise ValueError("Communication belongs to a different source")
            db.add(Communication(
                user_id=account.user_id, account_id=account.id, is_demo=account.is_demo,
                external_message_id=item.external_message_id, thread_id=item.thread_id,
                sender=item.sender, subject=item.subject, received_at=item.received_at,
                snippet=item.snippet, body_excerpt=item.body_excerpt, content_hash=item.content_hash,
                attachment_names=[attachment.name for attachment in item.attachments],
            ))
            run.imported_count += 1
            existing.add(item.external_message_id)
        if account.is_demo:
            save_demo_imports(db, run)

    def next_delay(self) -> float:
        with self.sessions() as db:
            next_job = db.scalar(select(func.min(SyncRun.available_at)).where(
                SyncRun.status == "queued", or_(SyncRun.is_demo.is_(True), self.settings.gmail_enabled),
            ))
            next_account = db.scalar(select(func.min(ConnectedAccount.next_sync_at)).where(
                ConnectedAccount.status.in_(("active", "error")),
                or_(ConnectedAccount.is_demo.is_(True), self.settings.gmail_enabled),
            ))
        due_times = [utc(due) for due in (next_job, next_account) if due is not None]
        delay = (min(due_times) - datetime.now(UTC)).total_seconds() if due_times else self.interval.total_seconds()
        return max(0.5, min(delay, self.interval.total_seconds()))


class JobRunner(Protocol):
    def notify(self) -> None: ...


class LocalJobRunner:
    def __init__(self, service: SyncService):
        self.service = service
        self.event = asyncio.Event()
        self.loop = None
        self.task = None
        self.stopping = False

    def start(self):
        self.loop = asyncio.get_running_loop()
        self.task = self.loop.create_task(self._work())

    async def stop(self):
        self.stopping = True
        self.event.set()
        if self.task is not None:
            await self.task

    def notify(self):
        if self.loop is not None and not self.stopping:
            self.loop.call_soon_threadsafe(self.event.set)

    async def _work(self):
        while not self.stopping:
            self.event.clear()
            try:
                await asyncio.to_thread(self.service.schedule, datetime.now(UTC))
                while not self.stopping and await asyncio.to_thread(self.service.run_one):
                    pass
                delay = await asyncio.to_thread(self.service.next_delay)
            except Exception as exc:
                logger.warning("Sync worker unavailable (%s)", type(exc).__name__)
                delay = 30
            if not self.stopping:
                try:
                    await asyncio.wait_for(self.event.wait(), timeout=delay)
                except TimeoutError:
                    pass
