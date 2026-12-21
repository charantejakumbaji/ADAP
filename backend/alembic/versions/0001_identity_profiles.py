"""Create ADAP users, sign-in identities, student profiles and preferences."""

from alembic import op
import sqlalchemy as sa

revision = "0001_identity_profiles"
down_revision = None
branch_labels = None
depends_on = None


def _timestamps():
    # Application defaults and on-update behavior stay in the SQLAlchemy models.
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def _user_id(*, primary_key: bool = False):
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, primary_key=primary_key,
    )


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("email", sa.String(320), unique=True),
        sa.Column("access_digest", sa.String(64), unique=True),
        sa.Column("refresh_digest", sa.String(64), unique=True),
        sa.Column("access_expires_at", sa.DateTime(timezone=True)),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True)),
        sa.Column("authenticated_at", sa.DateTime(timezone=True)),
        sa.Column("demo_expires_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.CheckConstraint(
            "(mode = 'real' AND email IS NOT NULL AND demo_expires_at IS NULL) OR "
            "(mode = 'demo' AND email IS NULL AND demo_expires_at IS NOT NULL)",
            name="user_mode",
        ),
        sa.CheckConstraint(
            "(access_digest IS NULL AND refresh_digest IS NULL AND access_expires_at IS NULL "
            "AND refresh_expires_at IS NULL AND authenticated_at IS NULL) OR "
            "(access_digest IS NOT NULL AND refresh_digest IS NOT NULL AND access_expires_at IS NOT NULL "
            "AND refresh_expires_at IS NOT NULL AND authenticated_at IS NOT NULL)",
            name="session_fields",
        ),
    )
    op.create_index("ix_demo_expiry", "users", ["demo_expires_at"])

    op.create_table(
        "auth_identities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user_id(),
        sa.Column("provider", sa.String(12), nullable=False),
        sa.Column("subject", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(256)),
        *_timestamps(),
        sa.UniqueConstraint("provider", "subject", name="uq_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_provider"),
        sa.CheckConstraint(
            "(provider = 'password' AND password_hash IS NOT NULL) OR "
            "(provider = 'google' AND password_hash IS NULL)",
            name="identity_type",
        ),
    )

    op.create_table(
        "student_profiles",
        _user_id(primary_key=True),
        sa.Column("college", sa.String(120), nullable=False),
        sa.Column("department", sa.String(120), nullable=False),
        sa.Column("academic_year", sa.Integer(), nullable=False),
        sa.Column("graduation_year", sa.Integer()),
        sa.Column("cgpa", sa.Numeric(4, 2)),
        sa.Column("active_backlogs", sa.Integer()),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("career_goals", sa.String(500), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("academic_year BETWEEN 1 AND 6", name="academic_year_range"),
        sa.CheckConstraint("graduation_year BETWEEN 2000 AND 2100", name="graduation_year_range"),
        sa.CheckConstraint("cgpa BETWEEN 0 AND 10", name="cgpa_range"),
        sa.CheckConstraint("active_backlogs BETWEEN 0 AND 100", name="backlogs_range"),
        sa.CheckConstraint("version >= 1", name="profile_version"),
    )

    op.create_table(
        "user_preferences",
        _user_id(primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("reminders_enabled", sa.Boolean(), nullable=False),
        sa.Column("lead_minutes", sa.Integer(), nullable=False),
        sa.Column("date_reminder_time", sa.Time()),
        sa.Column("external_consent_for", sa.String(255)),
        sa.Column("consented_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.CheckConstraint("lead_minutes >= 0", name="positive_lead"),
        sa.CheckConstraint("(external_consent_for IS NULL) = (consented_at IS NULL)", name="consent_pair"),
    )


def downgrade() -> None:
    op.drop_table("user_preferences")
    op.drop_table("student_profiles")
    op.drop_table("auth_identities")
    op.drop_index("ix_demo_expiry", table_name="users")
    op.drop_table("users")
