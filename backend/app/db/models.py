"""Milestone 1 tables. UTC timestamps, UUID keys and no raw session tokens."""
from datetime import datetime, time
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON, CheckConstraint, DateTime, ForeignKey, Index, Numeric,
    String, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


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
