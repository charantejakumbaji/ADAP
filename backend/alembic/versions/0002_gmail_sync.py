"""Add connected mailboxes, sync history and bounded message records."""

import sqlalchemy as sa
from alembic import op

revision = "0002_gmail_sync"
down_revision = "0001_identity_profiles"
branch_labels = None
depends_on = None


def _timestamps():
    return [
        sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
        for name in ("created_at", "updated_at")
    ]


def _owned_row():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        *_timestamps(),
    ]


def _account_fk(name):
    return sa.ForeignKeyConstraint(
        ["user_id", "account_id", "is_demo"],
        ["connected_accounts.user_id", "connected_accounts.id", "connected_accounts.is_demo"],
        ondelete="CASCADE", name=name,
    )


def upgrade():
    op.create_table(
        "connected_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("display_email", sa.String(320), nullable=False),
        sa.Column("mailbox_fingerprint", sa.String(64), nullable=False),
        sa.Column("identity_ciphertext", sa.LargeBinary()),
        sa.Column("refresh_ciphertext", sa.LargeBinary()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("history_id", sa.Text()),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("revocation_pending_until", sa.DateTime(timezone=True)),
        sa.Column("next_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.UniqueConstraint("user_id", "id", "is_demo", name="uq_account_owner_mode"),
        sa.UniqueConstraint("user_id", "mailbox_fingerprint", name="uq_user_mailbox"),
        sa.CheckConstraint(
            "status IN ('active','syncing','needs_reconnect','error','disconnected')",
            name="account_status",
        ),
        sa.CheckConstraint(
            "(is_demo AND identity_ciphertext IS NULL AND refresh_ciphertext IS NULL) OR "
            "(NOT is_demo AND identity_ciphertext IS NOT NULL AND "
            "((status IN ('needs_reconnect','disconnected') AND refresh_ciphertext IS NULL) OR "
            "(status IN ('active','syncing','error') AND refresh_ciphertext IS NOT NULL)))",
            name="account_credentials",
        ),
    )
    op.create_index("ix_account_schedule", "connected_accounts", ["next_sync_at", "status"])
    op.create_table(
        "sync_runs",
        *_owned_row(),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("mode", sa.String(16)),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("retry_attempt", sa.Integer(), nullable=False),
        sa.Column("seen_count", sa.Integer(), nullable=False),
        sa.Column("imported_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(48)),
        _account_fk("fk_run_account_owner_mode"),
        sa.CheckConstraint("status IN ('queued','running','succeeded','partial','failed','canceled')",
                           name="sync_run_status"),
        sa.CheckConstraint("mode IN ('initial','incremental','resync')", name="sync_run_mode"),
    )
    pending = sa.text("status IN ('queued','running')")
    op.create_index(
        "uq_account_pending_sync", "sync_runs", ["account_id"], unique=True,
        postgresql_where=pending, sqlite_where=pending,
    )
    op.create_index("ix_sync_ready", "sync_runs", ["status", "available_at"])
    op.create_index("ix_sync_history", "sync_runs", ["user_id", "account_id", "created_at"])
    op.create_table(
        "communications",
        *_owned_row(),
        sa.Column("external_message_id", sa.String(255), nullable=False),
        sa.Column("thread_id", sa.String(255)),
        sa.Column("sender", sa.String(512), nullable=False),
        sa.Column("subject", sa.String(512), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snippet", sa.String(500), nullable=False),
        sa.Column("body_excerpt", sa.String(4000), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("attachment_names", sa.JSON(), nullable=False),
        _account_fk("fk_communication_account_owner_mode"),
        sa.UniqueConstraint("account_id", "external_message_id", name="uq_account_external_message"),
    )
    op.create_index("ix_account_communications", "communications", ["user_id", "account_id", "received_at"])


def downgrade():
    op.drop_table("communications")
    op.drop_table("sync_runs")
    op.drop_table("connected_accounts")
