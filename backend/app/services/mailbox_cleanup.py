"""Remove task history before its mailbox, message or sync run is deleted."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session

from app.db.models import AIRun, ConnectedAccount, Extraction, Task, TaskRevision, User


def delete_task_history(db: Session, user_ids: list[UUID], account_id: UUID | None = None) -> None:
    # Older databases can still clean up demo inboxes before task history is installed.
    if not inspect(db.connection()).has_table("ai_runs"):
        return
    # PostgreSQL can check a foreign key before another cascade removes the
    # dependent row. Delete the dependants in order within the same transaction.
    for record in (TaskRevision, Extraction, Task, AIRun):
        statement = delete(record).where(record.user_id.in_(user_ids))
        if account_id is not None:
            statement = statement.where(record.account_id == account_id)
        db.execute(statement)


def expire_demo_users(db: Session, now: datetime) -> None:
    users = db.scalars(
        select(User.id)
        .where(User.mode == "demo", User.demo_expires_at <= now)
        .order_by(User.id)
        .with_for_update()
    ).all()
    if not users:
        return

    # Exclude concurrent writes from extraction, sync and inbox deletion while
    # cleaning up. Demo inbox creation already uses the user lock.
    db.scalars(
        select(ConnectedAccount.id)
        .where(ConnectedAccount.user_id.in_(users))
        .order_by(ConnectedAccount.id)
        .with_for_update()
    ).all()
    delete_task_history(db, list(users))
    db.execute(delete(User).where(User.id.in_(users)))
