"""Apply student decisions to saved notices."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import Category
from app.core.errors import ApiError
from app.db.models import AIRun, Communication, Extraction, Task
from app.services.task_revisions import apply_confirmation, deadline_values, locked_task, record_revision
from app.services.task_store import KINDS, create_from_extraction

IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Version = Annotated[int, Field(strict=True, ge=1)]


class Deadline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    clock: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @model_validator(mode="after")
    def valid_calendar_day(self):
        value = self.value()
        if isinstance(value, datetime):
            try:
                value.astimezone(timezone.utc)
            except OverflowError as exc:
                raise ValueError("Check the deadline year.") from exc
        return self

    def value(self) -> date | datetime:
        day = date.fromisoformat(self.day)
        if self.clock is None:
            return day
        return datetime.combine(day, time.fromisoformat(self.clock), tzinfo=IST)


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: Version
    title: Text | None = None
    category: Category | None = None
    action: Text | None = None
    deadline: Deadline | None = None
    eligibility: Text | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set - {"expected_version"}:
            raise ValueError("Choose a field to correct.")
        for field in ("title", "category"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError("Title and category cannot be cleared.")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["confirm", "reject", "separate"]
    task_id: UUID | None = None
    expected_version: Version | None = None
    deadline: Deadline | None = None

    @model_validator(mode="after")
    def check_target(self):
        if self.decision == "confirm":
            if not self.task_id or not self.expected_version:
                raise ValueError("Check the task and version first.")
        elif self.model_fields_set - {"decision"}:
            raise ValueError("Only confirmation accepts task information.")
        return self


def correct_task(db: Session, task: Task, data: Correction) -> Task:
    task = locked_task(db, user_id=task.user_id, account_id=task.account_id, task_id=task.id,
                       expected_version=data.expected_version)
    # Omitting a field preserves it. Clearing a fact explicitly puts it back in review.
    fields = data.model_fields_set - {"expected_version"}
    reasons = list(task.review_reasons)
    values = {}
    protected = set()
    for field in sorted(fields):
        value = getattr(data, field)
        if field == "deadline":
            updates = deadline_values(value.value() if value else None)
        elif field == "category":
            updates = {"tags": [value, *task.tags[1:]], "kind": KINDS[value]}
        elif field == "eligibility":
            audience = dict(task.audience)
            if value:
                audience["eligibility_text"] = value
            else:
                audience.pop("eligibility_text", None)
            updates = {"audience": audience}
        else:
            updates = {field: value}
        if value is None and field not in reasons:
            reasons.append(field)
        elif value is not None and field in reasons:
            reasons.remove(field)
        elif all(getattr(task, key) == item for key, item in updates.items()):
            continue
        protected.add(field)
        values.update(updates)
    values["review_reasons"] = reasons
    return record_revision(db, task, values, protected)


def pending_notices(owner: UUID, is_demo: bool):
    return select(Extraction, Communication).select_from(Extraction).join(AIRun).join(Communication).where(
        Extraction.user_id == owner, Extraction.disposition == "pending",
        Communication.is_demo.is_(is_demo),
    )


def original_notices(owner: UUID, is_demo: bool):
    """Fetch original matching data in one query even when several changes are pending."""
    return (select(Task, Communication.thread_id, Communication.sender,
                   Extraction.facts["category"].as_string().label("category"))
            .select_from(Extraction).join(Task).join_from(Extraction, AIRun).join(Communication)
            .where(Extraction.user_id == owner, Extraction.disposition == "linked",
                   Extraction.resolution_reason == "CREATED", Communication.is_demo.is_(is_demo),
                   Task.notice_state == "active").order_by(Task.id))


def possible_targets(originals, notice: Extraction, message: Communication) -> list[Task]:
    if not message.thread_id or notice.resolution_reason not in {
        "CONFIRM_EXTENSION", "CONFIRM_CANCELLATION", "CONFIRM_DUPLICATE",
    }:
        return []
    return [row.Task for row in originals
            if row.Task.account_id == notice.account_id and row.Task.user_id == notice.user_id
            and row.thread_id == message.thread_id and row.sender == message.sender
            and row.category == notice.facts.get("category")]


def is_later(new: date | datetime, old: date | datetime) -> bool:
    # Compare instants only if both notices specify an hour.
    if isinstance(old, datetime):
        old = (old if old.tzinfo else old.replace(tzinfo=timezone.utc)).astimezone(IST)
        if isinstance(new, datetime):
            return new > old
        old = old.date()
    return (new.date() if isinstance(new, datetime) else new) > old


def resolve_notice(db: Session, owner: UUID, is_demo: bool, account_id: UUID, extraction_id: UUID, data: Decision):
    row = db.execute(pending_notices(owner, is_demo).where(
        Extraction.id == extraction_id, Extraction.account_id == account_id,
    ).with_for_update(of=Extraction).execution_options(populate_existing=True)).one_or_none()
    if not row:
        raise ApiError(409, "ALREADY_REVIEWED", "This notice was already reviewed. Refresh the queue.")
    notice, message = row
    if data.decision == "reject":
        notice.disposition = "rejected"
        notice.resolution_reason = "STUDENT_REJECTED"
        return None

    if data.decision == "separate":
        if not notice.facts.get("title") or notice.facts.get("category") not in KINDS:
            raise ApiError(422, "MISSING_FACTS", "This notice needs a title and category.")
        return create_from_extraction(db, notice)

    originals = db.execute(original_notices(owner, is_demo).where(
        Task.id == data.task_id, Task.account_id == account_id,
    ))
    if not possible_targets(originals, notice, message):
        raise ApiError(409, "MATCH_UNAVAILABLE", "This match is unavailable. Refresh the queue.")
    key = dict(user_id=owner, account_id=account_id, task_id=data.task_id,
               expected_version=data.expected_version)
    task = locked_task(db, **key)
    extension = notice.resolution_reason == "CONFIRM_EXTENSION"
    if extension != bool(data.deadline):
        raise ApiError(422, "INVALID_DEADLINE", "Only an extension requires a verified new deadline.")
    if notice.resolution_reason == "CONFIRM_DUPLICATE":
        # Additional evidence has no effect on the current task fields or version.
        notice.task_id = task.id
        notice.disposition = "linked"
        notice.resolution_reason = "CONFIRMED_DUPLICATE"
        return task

    deadline = data.deadline.value() if data.deadline else None
    old = task.deadline_at or task.deadline_date
    if deadline and old and not is_later(deadline, old):
        raise ApiError(422, "NOT_LATER", "An extension must be later than the current deadline.")
    return apply_confirmation(db, task, deadline, notice)
