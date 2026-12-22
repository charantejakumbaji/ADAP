"""Student-confirmed changes. The caller supplies the session owner and transaction."""

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Extraction, Task, TaskRevision


def _value(value):
    if isinstance(value, datetime):
        # SQLite drops timezone metadata on retrieval. Stored instants are UTC.
        value = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return value.isoformat() if isinstance(value, date) else value


def locked_task(
    db: Session, *, user_id: UUID, account_id: UUID, task_id: UUID, expected_version: int,
) -> Task:
    task = db.scalar(select(Task).where(
        Task.user_id == user_id, Task.account_id == account_id, Task.id == task_id,
    ).with_for_update().execution_options(populate_existing=True))
    if task is None:
        raise LookupError("Task unavailable.")
    if task.version != expected_version:
        raise ValueError("Task changed. Reload before confirming.")
    return task


def deadline_values(deadline: date | datetime | None) -> dict:
    instant = isinstance(deadline, datetime)
    if instant and deadline.utcoffset() is None:
        raise ValueError("Include a timezone for an exact deadline.")
    return {
        "deadline_state": "exact" if instant else "date_only" if deadline else "unclear",
        "deadline_at": deadline.astimezone(UTC) if instant else None,
        "deadline_date": None if instant else deadline,
        "source_zone": str(deadline.tzinfo) if instant else None,
    }


def confirm_change(
    db: Session, *, user_id: UUID, account_id: UUID, task_id: UUID,
    expected_version: int, deadline: date | datetime | None = None,
    extraction_id: UUID | None = None,
) -> Task:
    """Confirm a deadline correction or explicitly match a pending change notice."""
    task = locked_task(db, user_id=user_id, account_id=account_id, task_id=task_id,
                       expected_version=expected_version)

    change = None
    if extraction_id is not None:
        change = db.scalar(select(Extraction).where(
            Extraction.user_id == user_id, Extraction.account_id == account_id,
            Extraction.id == extraction_id, Extraction.disposition == "pending",
            Extraction.resolution_reason.in_(("CONFIRM_EXTENSION", "CONFIRM_CANCELLATION")),
        ).with_for_update().execution_options(populate_existing=True))
        if change is None:
            raise LookupError("Change notice unavailable.")
    return apply_confirmation(db, task, deadline, change)


def apply_confirmation(db: Session, task: Task, deadline: date | datetime | None,
                       change: Extraction | None) -> Task:
    """Apply the confirmed proposal to the locked task without repeating lookups."""
    if change and change.resolution_reason == "CONFIRM_CANCELLATION":
        if deadline is not None:
            raise ValueError("A cancellation cannot supply a deadline.")
        change_type = "cancelled"
        values = {"notice_state": "cancelled"}
    else:
        if not isinstance(deadline, date) or task.notice_state != "active":
            raise ValueError("Confirm a deadline for an active task.")
        change_type = "extended" if change else "corrected"
        values = {
            **deadline_values(deadline),
            "review_reasons": [reason for reason in task.review_reasons if reason != "deadline"],
        }

    protected = "notice_state" if change_type == "cancelled" else "deadline"
    return record_revision(db, task, values, {protected}, change_type, change)


def record_revision(db: Session, task: Task, values: dict, protected: set[str],
                    change_type: str = "corrected", change: Extraction | None = None) -> Task:
    """The caller holds the task lock. Record only the differences in the same transaction."""
    differences = {}
    for field, value in values.items():
        old, new = _value(getattr(task, field)), _value(value)
        if old != new:
            differences[field] = {"old": old, "new": new}
            setattr(task, field, value)
    if change:
        change.task_id = task.id
        change.disposition = "linked"
        change.resolution_reason = "STUDENT_CONFIRMED"
    if differences:
        task.version += 1
        task.protected_fields = sorted(set(task.protected_fields) | protected)
        # Link the evidence before the revision references the composite foreign key.
        db.flush()
        db.add(TaskRevision(
            user_id=task.user_id, account_id=task.account_id, task_id=task.id,
            version=task.version, actor="student", extraction_id=change.id if change else None,
            change_type=change_type, changed_fields=differences,
            reason_code="CONFIRMED_NOTICE" if change else "MANUAL_CORRECTION",
        ))
    db.flush()
    return task
