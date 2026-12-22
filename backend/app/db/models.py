"""UTC timestamps, UUID keys and no raw credentials."""
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    LargeBinary, Numeric, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import ARRAY, JSONB


class Base(DeclarativeBase):
    pass


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "(mode = 'real' AND email IS NOT NULL AND demo_expires_at IS NULL) OR "
            "(mode = 'demo' AND email IS NULL AND demo_expires_at IS NOT NULL)",
            name="user_mode",
        ),
        CheckConstraint(
            "(access_digest IS NULL AND refresh_digest IS NULL AND access_expires_at IS NULL "
            "AND refresh_expires_at IS NULL AND authenticated_at IS NULL) OR "
            "(access_digest IS NOT NULL AND refresh_digest IS NOT NULL AND access_expires_at IS NOT NULL "
            "AND refresh_expires_at IS NOT NULL AND authenticated_at IS NOT NULL)",
            name="session_fields",
        ),
        Index("ix_demo_expiry", "demo_expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    mode: Mapped[str] = mapped_column(String(8), default="real")
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    access_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    refresh_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authenticated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    demo_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    profile: Mapped["StudentProfile | None"] = relationship(back_populates="user", passive_deletes=True)

    @property
    def profile_complete(self) -> bool:
        return bool(self.profile and self.profile.profile_complete)


class AuthIdentity(Timestamps, Base):
    __tablename__ = "auth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_provider_subject"),
        UniqueConstraint("user_id", "provider", name="uq_user_provider"),
        CheckConstraint(
            "(provider = 'password' AND password_hash IS NOT NULL) OR "
            "(provider = 'google' AND password_hash IS NULL)", name="identity_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(12))
    subject: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str | None] = mapped_column(String(256))


class StudentProfile(Timestamps, Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint("academic_year BETWEEN 1 AND 6", name="academic_year_range"),
        CheckConstraint("graduation_year BETWEEN 2000 AND 2100", name="graduation_year_range"),
        CheckConstraint("cgpa BETWEEN 0 AND 10", name="cgpa_range"),
        CheckConstraint("active_backlogs BETWEEN 0 AND 100", name="backlogs_range"),
        CheckConstraint("version >= 1", name="profile_version"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    college: Mapped[str] = mapped_column(String(120))
    department: Mapped[str] = mapped_column(String(120))
    academic_year: Mapped[int]
    graduation_year: Mapped[int | None]
    cgpa: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    active_backlogs: Mapped[int | None]
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    interests: Mapped[list[str]] = mapped_column(JSON, default=list)
    career_goals: Mapped[str] = mapped_column(String(500), default="")
    version: Mapped[int] = mapped_column(default=1)
    user: Mapped[User] = relationship(back_populates="profile")

    @property
    def profile_complete(self) -> bool:
        return bool(self.college and self.department and self.academic_year)


class UserPreference(Timestamps, Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("lead_minutes >= 0", name="positive_lead"),
        CheckConstraint("(external_consent_for IS NULL) = (consented_at IS NULL)", name="consent_pair"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    reminders_enabled: Mapped[bool] = mapped_column(default=False)
    lead_minutes: Mapped[int] = mapped_column(default=60)
    date_reminder_time: Mapped[time | None]
    external_consent_for: Mapped[str | None] = mapped_column(String(255))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConnectedAccount(Timestamps, Base):
    __tablename__ = "connected_accounts"
    __table_args__ = (
        Index("uq_account_owner_id", "user_id", "id", unique=True),
        UniqueConstraint("user_id", "id", "is_demo", name="uq_account_owner_mode"),
        UniqueConstraint("user_id", "mailbox_fingerprint", name="uq_user_mailbox"),
        CheckConstraint(
            "status IN ('active','syncing','needs_reconnect','error','disconnected')",
            name="account_status",
        ),
        CheckConstraint(
            "(is_demo AND identity_ciphertext IS NULL AND refresh_ciphertext IS NULL) OR "
            "(NOT is_demo AND identity_ciphertext IS NOT NULL AND "
            "((status IN ('needs_reconnect','disconnected') AND refresh_ciphertext IS NULL) OR "
            "(status IN ('active','syncing','error') AND refresh_ciphertext IS NOT NULL)))",
            name="account_credentials",
        ),
        Index("ix_account_schedule", "next_sync_at", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(32))
    is_demo: Mapped[bool]
    display_email: Mapped[str] = mapped_column(String(320))
    mailbox_fingerprint: Mapped[str] = mapped_column(String(64))
    identity_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    refresh_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(20))
    history_id: Mapped[str | None] = mapped_column(Text)
    generation: Mapped[int] = mapped_column(default=1)
    revocation_pending_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncRun(Timestamps, Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        Index("uq_sync_owner_id", "user_id", "account_id", "id", unique=True),
        ForeignKeyConstraint(
            ["user_id", "account_id", "is_demo"],
            ["connected_accounts.user_id", "connected_accounts.id", "connected_accounts.is_demo"],
            ondelete="CASCADE", name="fk_run_account_owner_mode",
        ),
        CheckConstraint(
            "status IN ('queued','running','succeeded','partial','failed','canceled')",
            name="sync_run_status",
        ),
        CheckConstraint(
            "mode IN ('initial','incremental','resync')",
            name="sync_run_mode",
        ),
        Index(
            "uq_account_pending_sync", "account_id", unique=True,
            postgresql_where=text("status IN ('queued','running')"),
            sqlite_where=text("status IN ('queued','running')"),
        ),
        Index("ix_sync_ready", "status", "available_at"),
        Index("ix_sync_history", "user_id", "account_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID]
    account_id: Mapped[UUID]
    is_demo: Mapped[bool]
    status: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str | None] = mapped_column(String(16))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_attempt: Mapped[int] = mapped_column(default=0)
    seen_count: Mapped[int] = mapped_column(default=0)
    imported_count: Mapped[int] = mapped_column(default=0)
    duplicate_count: Mapped[int] = mapped_column(default=0)
    failed_count: Mapped[int] = mapped_column(default=0)
    truncated: Mapped[bool] = mapped_column(default=False)
    error_code: Mapped[str | None] = mapped_column(String(48))


class Communication(Timestamps, Base):
    __tablename__ = "communications"
    __table_args__ = (
        Index("uq_communication_owner_id", "user_id", "account_id", "id", unique=True),
        ForeignKeyConstraint(
            ["user_id", "account_id", "is_demo"],
            ["connected_accounts.user_id", "connected_accounts.id", "connected_accounts.is_demo"],
            ondelete="CASCADE", name="fk_communication_account_owner_mode",
        ),
        UniqueConstraint("account_id", "external_message_id", name="uq_account_external_message"),
        Index("ix_account_communications", "user_id", "account_id", "received_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID]
    account_id: Mapped[UUID]
    is_demo: Mapped[bool]
    external_message_id: Mapped[str] = mapped_column(String(255))
    thread_id: Mapped[str | None] = mapped_column(String(255))
    sender: Mapped[str] = mapped_column(String(512))
    subject: Mapped[str] = mapped_column(String(512))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snippet: Mapped[str] = mapped_column(String(500))
    body_excerpt: Mapped[str] = mapped_column(String(4000))
    content_hash: Mapped[str] = mapped_column(String(64))
    attachment_names: Mapped[list[str]] = mapped_column(JSON)


# PostgreSQL uses native JSONB and text arrays. SQLite tests use JSON for both.
DOCUMENT = JSON().with_variant(JSONB(), "postgresql")
STRINGS = JSON().with_variant(ARRAY(Text()), "postgresql")


class InboxRow(Timestamps):
    user_id: Mapped[UUID] = mapped_column(primary_key=True, sort_order=-2)
    account_id: Mapped[UUID] = mapped_column(primary_key=True, sort_order=-1)


def document_shape(column: str, shape: str):
    return CheckConstraint(
        f"jsonb_typeof({column}) = '{shape}'", name=f"ck_{column}_shape"
    ).ddl_if(dialect="postgresql")


class AIRun(InboxRow, Base):
    __tablename__ = "ai_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "account_id", "communication_id"],
            ["communications.user_id", "communications.account_id", "communications.id"],
            ondelete="CASCADE", name="fk_ai_communication",
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id", "sync_run_id"],
            ["sync_runs.user_id", "sync_runs.account_id", "sync_runs.id"], name="fk_ai_sync",
        ),
        CheckConstraint("duration_ms >= 0", name="ai_duration"),
        CheckConstraint("status IN ('running','success','invalid_output','blocked','timeout','failed')",
                        name="ai_status"),
        CheckConstraint("(status = 'running') = (finished_at IS NULL)", name="ai_finished"),
        Index("ix_ai_attempts", "user_id", "account_id", "communication_id", "created_at"),
        Index("ix_ai_sync", "user_id", "account_id", "sync_run_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    communication_id: Mapped[UUID]
    sync_run_id: Mapped[UUID | None]
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(100))
    schema_version: Mapped[str] = mapped_column(String(32))
    prompt_version: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(48))


class Task(InboxRow, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "account_id"], ["connected_accounts.user_id", "connected_accounts.id"],
                             ondelete="CASCADE", name="fk_task_account"),
        CheckConstraint("version >= 1", name="task_version"),
        CheckConstraint("kind IN ('task','event','deadline','opportunity')", name="task_kind"),
        CheckConstraint("progress IN ('open','completed','dismissed')", name="task_progress"),
        CheckConstraint("notice_state IN ('active','cancelled')", name="task_notice"),
        CheckConstraint(
            "(deadline_state = 'date_only' AND deadline_date IS NOT NULL AND deadline_at IS NULL) OR "
            "(deadline_state = 'exact' AND deadline_date IS NULL AND deadline_at IS NOT NULL) OR "
            "(deadline_state IN ('absent','unclear') AND deadline_date IS NULL AND deadline_at IS NULL)",
            name="task_deadline",
        ),
        CheckConstraint("event_start_date IS NULL OR event_start_at IS NULL", name="task_start"),
        CheckConstraint("event_end_date IS NULL OR event_end_at IS NULL", name="task_end"),
        CheckConstraint(
            "event_end_date IS NULL OR (event_start_date IS NOT NULL AND event_end_date >= event_start_date)",
            name="task_event_dates",
        ),
        CheckConstraint(
            "event_end_at IS NULL OR (event_start_at IS NOT NULL AND event_end_at >= event_start_at)",
            name="task_event_times",
        ),
        document_shape("audience", "object"),
        Index("uq_task_identity", "user_id", "account_id", "identity_key", unique=True,
              postgresql_where=text("identity_key IS NOT NULL"), sqlite_where=text("identity_key IS NOT NULL")),
        *(Index(f"ix_task_{column}", "user_id", "account_id", column,
                postgresql_where=text(f"progress = 'open' AND notice_state = 'active' AND {column} IS NOT NULL"),
                sqlite_where=text(f"progress = 'open' AND notice_state = 'active' AND {column} IS NOT NULL"))
          for column in ("deadline_at", "deadline_date", "event_start_at", "event_start_date")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version: Mapped[int] = mapped_column(default=1)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(500))
    action: Mapped[str | None] = mapped_column(String(500))
    identity_key: Mapped[str | None] = mapped_column(String(128))
    progress: Mapped[str] = mapped_column(String(16), default="open")
    notice_state: Mapped[str] = mapped_column(String(16), default="active")
    review_reasons: Mapped[list[str]] = mapped_column(STRINGS, default=list)
    protected_fields: Mapped[list[str]] = mapped_column(STRINGS, default=list)
    audience: Mapped[dict] = mapped_column(DOCUMENT, default=dict)
    tags: Mapped[list[str]] = mapped_column(STRINGS, default=list)
    deadline_state: Mapped[str] = mapped_column(String(12))
    deadline_date: Mapped[date | None]
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_start_date: Mapped[date | None]
    event_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_end_date: Mapped[date | None]
    event_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_zone: Mapped[str | None] = mapped_column(String(64))


class Extraction(InboxRow, Base):
    __tablename__ = "extractions"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "account_id", "ai_run_id"],
                             ["ai_runs.user_id", "ai_runs.account_id", "ai_runs.id"],
                             ondelete="CASCADE", name="fk_extraction_run"),
        ForeignKeyConstraint(["user_id", "account_id", "task_id"],
                             ["tasks.user_id", "tasks.account_id", "tasks.id"], name="fk_extraction_task"),
        UniqueConstraint("user_id", "account_id", "ai_run_id", "ordinal", name="uq_run_candidate"),
        UniqueConstraint("user_id", "account_id", "task_id", "id", name="uq_task_evidence"),
        CheckConstraint("ordinal >= 0", name="candidate_ordinal"),
        CheckConstraint(
            "(disposition = 'linked' AND task_id IS NOT NULL) OR "
            "(disposition IN ('pending','rejected') AND task_id IS NULL)", name="extraction_link",
        ),
        document_shape("facts", "object"),
        document_shape("evidence", "array"),
        Index("ix_pending_extractions", "user_id", "account_id", "created_at",
              postgresql_where=text("disposition = 'pending'"), sqlite_where=text("disposition = 'pending'")),
        Index("ix_evidence_expiry", "evidence_expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ai_run_id: Mapped[UUID]
    ordinal: Mapped[int]
    task_id: Mapped[UUID | None]
    disposition: Mapped[str] = mapped_column(String(12))
    resolution_reason: Mapped[str | None] = mapped_column(String(64))
    facts: Mapped[dict] = mapped_column(DOCUMENT)
    evidence: Mapped[list[dict]] = mapped_column(DOCUMENT)
    evidence_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TaskRevision(InboxRow, Base):
    __tablename__ = "task_revisions"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "account_id", "task_id"],
                             ["tasks.user_id", "tasks.account_id", "tasks.id"],
                             ondelete="CASCADE", name="fk_revision_task"),
        ForeignKeyConstraint(["user_id", "account_id", "task_id", "extraction_id"],
                             ["extractions.user_id", "extractions.account_id", "extractions.task_id", "extractions.id"],
                             name="fk_revision_evidence"),
        CheckConstraint("version >= 1", name="revision_version"),
        CheckConstraint("actor IN ('student','system')", name="revision_actor"),
        document_shape("changed_fields", "object"),
    )

    task_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[UUID | None]
    actor: Mapped[str] = mapped_column(String(12))
    change_type: Mapped[str] = mapped_column(String(32))
    changed_fields: Mapped[dict] = mapped_column(DOCUMENT)
    reason_code: Mapped[str] = mapped_column(String(64))
