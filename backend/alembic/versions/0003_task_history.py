"""Persist owned AI attempts, candidates, current tasks and revision history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_task_history"
down_revision = "0002_gmail_sync"
branch_labels = None
depends_on = None


def upgrade():
    # Install referenced keys before creating the composite foreign keys.
    op.create_index("uq_account_owner_id", "connected_accounts", ["user_id", "id"], unique=True)
    op.create_index("uq_communication_owner_id", "communications", ["user_id", "account_id", "id"], unique=True)
    op.create_index("uq_sync_owner_id", "sync_runs", ["user_id", "account_id", "id"], unique=True)
    document = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    strings = sa.JSON().with_variant(postgresql.ARRAY(sa.Text()), "postgresql")

    op.create_table(
        'tasks',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('title', sa.String(length=500), nullable=False),
        sa.Column('action', sa.String(length=500), nullable=True),
        sa.Column('identity_key', sa.String(length=128), nullable=True),
        sa.Column('progress', sa.String(length=16), nullable=False),
        sa.Column('notice_state', sa.String(length=16), nullable=False),
        sa.Column('review_reasons', strings, nullable=False),
        sa.Column('protected_fields', strings, nullable=False),
        sa.Column('audience', document, nullable=False),
        sa.Column('tags', strings, nullable=False),
        sa.Column('deadline_state', sa.String(length=12), nullable=False),
        sa.Column('deadline_date', sa.Date(), nullable=True),
        sa.Column('deadline_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('event_start_date', sa.Date(), nullable=True),
        sa.Column('event_start_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('event_end_date', sa.Date(), nullable=True),
        sa.Column('event_end_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('source_zone', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(deadline_state = 'date_only' AND deadline_date IS NOT NULL AND deadline_at IS NULL) OR (deadline_state = 'exact' AND deadline_date IS NULL AND deadline_at IS NOT NULL) OR (deadline_state IN ('absent','unclear') AND deadline_date IS NULL AND deadline_at IS NULL)", name='task_deadline'),
        sa.CheckConstraint("jsonb_typeof(audience) = 'object'", name='ck_audience_shape').ddl_if(dialect='postgresql'),
        sa.CheckConstraint("kind IN ('task','event','deadline','opportunity')", name='task_kind'),
        sa.CheckConstraint("notice_state IN ('active','cancelled')", name='task_notice'),
        sa.CheckConstraint("progress IN ('open','completed','dismissed')", name='task_progress'),
        sa.CheckConstraint('event_end_at IS NULL OR (event_start_at IS NOT NULL AND event_end_at >= event_start_at)', name='task_event_times'),
        sa.CheckConstraint('event_end_date IS NULL OR (event_start_date IS NOT NULL AND event_end_date >= event_start_date)', name='task_event_dates'),
        sa.CheckConstraint('event_end_date IS NULL OR event_end_at IS NULL', name='task_end'),
        sa.CheckConstraint('event_start_date IS NULL OR event_start_at IS NULL', name='task_start'),
        sa.CheckConstraint('version >= 1', name='task_version'),
        sa.ForeignKeyConstraint(['user_id', 'account_id'], ['connected_accounts.user_id', 'connected_accounts.id'], name='fk_task_account', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'account_id', 'id')
    )
    for column in ("deadline_date", "deadline_at", "event_start_date", "event_start_at"):
        active = sa.text(f"progress = 'open' AND notice_state = 'active' AND {column} IS NOT NULL")
        op.create_index(f"ix_task_{column}", "tasks", ["user_id", "account_id", column],
                        postgresql_where=active, sqlite_where=active)
    op.create_index('uq_task_identity', 'tasks', ['user_id', 'account_id', 'identity_key'], unique=True, postgresql_where=sa.text('identity_key IS NOT NULL'), sqlite_where=sa.text('identity_key IS NOT NULL'))

    op.create_table(
        'ai_runs',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('communication_id', sa.Uuid(), nullable=False),
        sa.Column('sync_run_id', sa.Uuid(), nullable=True),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=False),
        sa.Column('schema_version', sa.String(length=32), nullable=False),
        sa.Column('prompt_version', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('error_code', sa.String(length=48), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(status = 'running') = (finished_at IS NULL)", name='ai_finished'),
        sa.CheckConstraint("status IN ('running','success','invalid_output','blocked','timeout','failed')", name='ai_status'),
        sa.CheckConstraint('duration_ms >= 0', name='ai_duration'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'communication_id'], ['communications.user_id', 'communications.account_id', 'communications.id'], name='fk_ai_communication', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'sync_run_id'], ['sync_runs.user_id', 'sync_runs.account_id', 'sync_runs.id'], name='fk_ai_sync'),
        sa.PrimaryKeyConstraint('user_id', 'account_id', 'id')
    )
    op.create_index('ix_ai_attempts', 'ai_runs', ['user_id', 'account_id', 'communication_id', 'created_at'], unique=False)
    op.create_index('ix_ai_sync', 'ai_runs', ['user_id', 'account_id', 'sync_run_id'], unique=False)

    op.create_table(
        'extractions',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('ai_run_id', sa.Uuid(), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('task_id', sa.Uuid(), nullable=True),
        sa.Column('disposition', sa.String(length=12), nullable=False),
        sa.Column('resolution_reason', sa.String(length=64), nullable=True),
        sa.Column('facts', document, nullable=False),
        sa.Column('evidence', document, nullable=False),
        sa.Column('evidence_expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(disposition = 'linked' AND task_id IS NOT NULL) OR (disposition IN ('pending','rejected') AND task_id IS NULL)", name='extraction_link'),
        sa.CheckConstraint("jsonb_typeof(evidence) = 'array'", name='ck_evidence_shape').ddl_if(dialect='postgresql'),
        sa.CheckConstraint("jsonb_typeof(facts) = 'object'", name='ck_facts_shape').ddl_if(dialect='postgresql'),
        sa.CheckConstraint('ordinal >= 0', name='candidate_ordinal'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'ai_run_id'], ['ai_runs.user_id', 'ai_runs.account_id', 'ai_runs.id'], name='fk_extraction_run', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'task_id'], ['tasks.user_id', 'tasks.account_id', 'tasks.id'], name='fk_extraction_task'),
        sa.PrimaryKeyConstraint('user_id', 'account_id', 'id'),
        sa.UniqueConstraint('user_id', 'account_id', 'ai_run_id', 'ordinal', name='uq_run_candidate'),
        sa.UniqueConstraint('user_id', 'account_id', 'task_id', 'id', name='uq_task_evidence')
    )
    op.create_index('ix_evidence_expiry', 'extractions', ['evidence_expires_at'], unique=False)
    op.create_index('ix_pending_extractions', 'extractions', ['user_id', 'account_id', 'created_at'], unique=False, postgresql_where=sa.text("disposition = 'pending'"), sqlite_where=sa.text("disposition = 'pending'"))

    op.create_table(
        'task_revisions',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('task_id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('extraction_id', sa.Uuid(), nullable=True),
        sa.Column('actor', sa.String(length=12), nullable=False),
        sa.Column('change_type', sa.String(length=32), nullable=False),
        sa.Column('changed_fields', document, nullable=False),
        sa.Column('reason_code', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("actor IN ('student','system')", name='revision_actor'),
        sa.CheckConstraint("jsonb_typeof(changed_fields) = 'object'", name='ck_changed_fields_shape').ddl_if(dialect='postgresql'),
        sa.CheckConstraint('version >= 1', name='revision_version'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'task_id', 'extraction_id'], ['extractions.user_id', 'extractions.account_id', 'extractions.task_id', 'extractions.id'], name='fk_revision_evidence'),
        sa.ForeignKeyConstraint(['user_id', 'account_id', 'task_id'], ['tasks.user_id', 'tasks.account_id', 'tasks.id'], name='fk_revision_task', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'account_id', 'task_id', 'version')
    )


def downgrade():
    op.drop_table("task_revisions")
    op.drop_table("extractions")
    op.drop_table("ai_runs")
    op.drop_table("tasks")
    op.drop_index("uq_sync_owner_id", table_name="sync_runs")
    op.drop_index("uq_communication_owner_id", table_name="communications")
    op.drop_index("uq_account_owner_id", table_name="connected_accounts")
