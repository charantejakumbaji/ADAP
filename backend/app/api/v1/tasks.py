"""Read stored demo tasks. Only the sync worker performs extraction."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import Date, Text, cast, func, or_, select, tuple_, type_coerce
from sqlalchemy.dialects.postgresql import ARRAY

from app.ai.base import Category
from app.api.v1.auth import Database, get_current_user
from app.core.errors import ApiError
from app.db.models import AIRun, Communication, ConnectedAccount, Extraction, Task, TaskRevision, User
from app.services.sync_runner import utc
from app.services.task_reviews import (
    Correction, Decision, correct_task, original_notices, pending_notices, possible_targets, resolve_notice,
)

router = APIRouter(tags=["Tasks"])
Timestamp = Annotated[datetime, AfterValidator(utc)]


def demo_owner(user: Annotated[User, Depends(get_current_user)]) -> UUID:
    if user.mode != "demo":
        raise ApiError(403, "DEMO_ONLY", "Tasks are available in demo mode.")
    return user.id


Owner = Annotated[UUID, Depends(demo_owner)]


class Inbox(BaseModel):
    id: UUID
    email: str


class Source(BaseModel):
    id: UUID
    is_demo: bool
    subject: str
    received_at: Timestamp
    reason: str | None
    provider: str
    model: str


class TaskView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    version: int
    title: str
    kind: str
    action: str | None
    progress: str
    notice_state: str
    deadline_state: str
    deadline_at: Timestamp | None
    deadline_date: date | None
    created_at: Timestamp
    review_reasons: list[str]
    protected_fields: list[str]
    category: str | None = None
    eligibility_text: str | None = None
    review_details: dict[str, str] = {}
    sources: list[Source] = []


class TaskPage(BaseModel):
    items: list[TaskView]
    inboxes: list[Inbox]
    total: int
    offset: int
    limit: int


class SourceView(BaseModel):
    id: UUID
    is_demo: bool
    sender: str
    subject: str
    received_at: Timestamp
    expired: bool
    quotes: list[str]


class Revision(BaseModel):
    version: int
    created_at: Timestamp
    actor: str
    change_type: str
    reason_code: str
    changed_fields: dict[str, dict]
    source_id: UUID | None


class History(BaseModel):
    items: list[Revision]


def _tasks(owner: UUID):
    # SQLAlchemy follows the composite foreign keys, including owner and inbox.
    return select(Task).join(ConnectedAccount).where(
        Task.user_id == owner, ConnectedAccount.is_demo.is_(True),
    )


def _needs_review(db: Database):
    length = func.cardinality if db.get_bind().dialect.name == "postgresql" else func.json_array_length
    return (Task.notice_state == "active") & (length(Task.review_reasons) > 0)


def _owned_task(db: Database, owner: UUID, task_id: UUID) -> Task:
    matches = db.scalars(_tasks(owner).where(Task.id == task_id).limit(2)).all()
    if len(matches) != 1:
        raise ApiError(404, "TASK_UNAVAILABLE", "Task unavailable.")
    return matches[0]


def _linked_sources(owner: UUID):
    return select(
        Extraction.account_id, Extraction.task_id, Extraction.resolution_reason,
        Extraction.facts, AIRun.provider, AIRun.model,
        Communication.id, Communication.subject, Communication.received_at, Communication.is_demo,
    ).select_from(Extraction).join(AIRun).join(Communication).where(
        Extraction.user_id == owner, Extraction.disposition == "linked",
        Communication.is_demo.is_(True),
    )


def _views(db: Database, owner: UUID, tasks) -> list[TaskView]:
    # Fetch the page's sources together so duplicate evidence never duplicates a task.
    views = {}
    for task in tasks:
        view = TaskView.model_validate(task)
        view.category = task.tags[0] if task.tags else None
        view.eligibility_text = task.audience.get("eligibility_text")
        views[task.account_id, task.id] = view
    if not views:
        return []
    query = _linked_sources(owner).where(
        tuple_(Extraction.account_id, Extraction.task_id).in_(list(views)),
    ).order_by(Communication.received_at.desc(), Communication.id, Extraction.ordinal)
    for row in db.execute(query):
        view = views[row.account_id, row.task_id]
        view.sources.append(Source(
            id=row.id, subject=row.subject, received_at=row.received_at, is_demo=row.is_demo,
            reason=row.resolution_reason, provider=row.provider, model=row.model,
        ))
        # A later correction can clear a review flag from the initial extraction.
        if row.resolution_reason in {"CREATED", "KEPT_SEPARATE"}:
            reasons = row.facts.get("review_reasons", {})
            view.review_details = {key: reasons[key] for key in view.review_reasons if key in reasons}
    return list(views.values())


@router.get("/tasks")
def list_demo_tasks(
    owner: Owner, db: Database, q: Annotated[str, Query(max_length=100)] = "",
    category: Category | None = None, account_id: UUID | None = None,
    progress: Literal["open", "completed", "dismissed"] | None = None,
    needs_review: bool | None = None, sort: Literal["deadline", "created"] = "deadline",
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> TaskPage:
    query = _tasks(owner)
    if q.strip():
        query = query.where(or_(
            Task.title.icontains(q.strip(), autoescape=True),
            Task.action.icontains(q.strip(), autoescape=True),
        ))
    if account_id:
        query = query.where(Task.account_id == account_id)
    if progress:
        query = query.where(Task.progress == progress)

    # PostgreSQL stores native text arrays. SQLite tests use JSON arrays.
    postgres = db.get_bind().dialect.name == "postgresql"
    if category:
        # The first tag is the saved category. PostgreSQL array positions start at 1.
        first = (type_coerce(Task.tags, ARRAY(Text))[1] if postgres
                 else func.json_extract(Task.tags, "$[0]"))
        query = query.where(first == category)
    if needs_review is not None:
        query = query.where(_needs_review(db) == needs_review)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    if sort == "deadline":
        # Compare calendar days in India without assigning a time to date-only notices.
        day = (cast(func.timezone("Asia/Kolkata", Task.deadline_at), Date) if postgres
               else func.date(Task.deadline_at, "+330 minutes"))
        query = query.order_by(func.coalesce(Task.deadline_date, day).asc().nulls_last(),
                               Task.deadline_at.asc().nulls_last())
    page = query.order_by(Task.created_at.desc(), Task.id, Task.account_id).limit(limit).offset(offset)
    inboxes = db.execute(select(ConnectedAccount.id, ConnectedAccount.display_email).where(
        ConnectedAccount.user_id == owner, ConnectedAccount.is_demo.is_(True),
    ).order_by(ConnectedAccount.display_email))
    return TaskPage(
        items=_views(db, owner, db.scalars(page)), total=total, limit=limit, offset=offset,
        inboxes=[Inbox(id=key, email=email) for key, email in inboxes],
    )


@router.get("/tasks/{task_id}")
def task_detail(task_id: UUID, owner: Owner, db: Database) -> TaskView:
    return _views(db, owner, [_owned_task(db, owner, task_id)])[0]


@router.get("/tasks/{task_id}/revisions")
def task_history(task_id: UUID, owner: Owner, db: Database) -> History:
    task = _owned_task(db, owner, task_id)
    # Manual corrections have no extraction. An inner join would hide those revisions.
    rows = db.execute(select(TaskRevision, AIRun.communication_id).select_from(TaskRevision)
                      .outerjoin(Extraction).outerjoin(AIRun).where(
                          TaskRevision.user_id == owner, TaskRevision.account_id == task.account_id,
                          TaskRevision.task_id == task.id,
                      ).order_by(TaskRevision.version.desc()))
    return History(items=[Revision(
        version=revision.version, created_at=revision.created_at,
        actor=revision.actor, change_type=revision.change_type,
        reason_code=revision.reason_code, changed_fields=revision.changed_fields, source_id=source,
    ) for revision, source in rows])


@router.get("/communications/{communication_id}")
def task_source(communication_id: UUID, owner: Owner, db: Database, task_id: UUID) -> SourceView:
    rows = db.execute(_linked_sources(owner).add_columns(
        Communication.sender, Communication.body_excerpt, Extraction.evidence, Extraction.evidence_expires_at,
    ).where(Communication.id == communication_id, Extraction.task_id == task_id)).all()
    if not rows:
        raise ApiError(404, "SOURCE_UNAVAILABLE", "Source unavailable.")
    return _source_view(rows)


def _source_view(rows) -> SourceView:
    now = datetime.now(UTC)
    quotes = []
    expired = True
    for row in rows:
        if utc(row.evidence_expires_at) <= now:
            continue
        expired = False
        # Offsets are Python character positions. Return only the verified slices.
        for span in row.evidence:
            start, end = span.get("start"), span.get("end")
            if type(start) is int and type(end) is int and 0 <= start < end <= len(row.body_excerpt):
                quote = row.body_excerpt[start:end]
                if quote not in quotes:
                    quotes.append(quote)
    message = rows[0]
    return SourceView(id=message.id, is_demo=message.is_demo, subject=message.subject, sender=message.sender,
                      received_at=message.received_at, expired=expired, quotes=quotes)


class Proposal(BaseModel):
    id: UUID
    account_id: UUID
    reason: str
    source: SourceView
    targets: list[TaskView]
    can_separate: bool


class Reviews(BaseModel):
    tasks: list[TaskView]
    proposals: list[Proposal]
    inboxes: list[Inbox]
    total: int


@router.get("/reviews/count")
def review_count(owner: Owner, db: Database) -> dict[str, int]:
    flagged = _tasks(owner).where(_needs_review(db)).with_only_columns(func.count(Task.id)).scalar_subquery()
    proposals = pending_notices(owner).with_only_columns(func.count(Extraction.id)).scalar_subquery()
    return {"total": db.scalar(select(flagged + proposals))}


@router.get("/reviews")
def reviews(owner: Owner, db: Database) -> Reviews:
    # The demo is bounded to three synthetic inboxes. Fetch task sources once per queue.
    active = db.scalars(_tasks(owner).where(Task.notice_state == "active").order_by(Task.created_at, Task.id))
    views = _views(db, owner, active)
    by_id = {(task.account_id, task.id): task for task in views}
    tasks = [task for task in views if task.review_reasons]
    originals = db.execute(original_notices(owner)).all()
    proposals = []
    pending = pending_notices(owner).add_columns(
        Communication.id, Communication.subject, Communication.sender, Communication.received_at, Communication.is_demo,
        Communication.body_excerpt, Extraction.evidence, Extraction.evidence_expires_at,
    ).order_by(Communication.received_at, Extraction.id)
    for row in db.execute(pending):
        notice, message = row.Extraction, row.Communication
        matches = possible_targets(originals, notice, message)
        proposals.append(Proposal(
            id=notice.id, account_id=notice.account_id, reason=notice.resolution_reason or "UNMATCHED",
            source=_source_view([row]), targets=[by_id[key] for task in matches
                                                if (key := (task.account_id, task.id)) in by_id],
            can_separate=bool(notice.facts.get("title") and notice.facts.get("category")),
        ))
    inboxes = db.execute(select(ConnectedAccount.id, ConnectedAccount.display_email).where(
        ConnectedAccount.user_id == owner, ConnectedAccount.is_demo.is_(True),
    ).order_by(ConnectedAccount.display_email))
    return Reviews(tasks=tasks, proposals=proposals, total=len(tasks) + len(proposals),
                   inboxes=[Inbox(id=key, email=email) for key, email in inboxes])


def _lock_inbox(db: Database, owner: UUID, account_id: UUID) -> None:
    # Match the sync and deletion lock order before mutating any task or extraction.
    inbox = db.scalar(select(ConnectedAccount.id).where(
        ConnectedAccount.id == account_id, ConnectedAccount.user_id == owner,
        ConnectedAccount.is_demo.is_(True),
    ).with_for_update())
    if not inbox:
        raise ApiError(404, "INBOX_UNAVAILABLE", "Inbox unavailable.")


@router.patch("/tasks/{task_id}")
def edit_task(task_id: UUID, data: Correction, owner: Owner, db: Database) -> TaskView:
    task = _owned_task(db, owner, task_id)
    _lock_inbox(db, owner, task.account_id)
    try:
        updated = correct_task(db, task, data)
    except (ValueError, LookupError) as error:
        raise ApiError(409, "TASK_CHANGED", "Task changed. Reload and compare before saving.") from error
    result = _views(db, owner, [updated])[0]
    db.commit()
    return result


@router.post("/extractions/{extraction_id}/resolve")
def decide(extraction_id: UUID, data: Decision, owner: Owner, db: Database) -> dict[str, UUID | None]:
    accounts = db.scalars(select(Extraction.account_id).join(AIRun).join(Communication).where(
        Extraction.id == extraction_id, Extraction.user_id == owner, Communication.is_demo.is_(True),
    ).limit(2)).all()
    if len(accounts) != 1:
        raise ApiError(404, "NOTICE_UNAVAILABLE", "Notice unavailable.")
    _lock_inbox(db, owner, accounts[0])
    try:
        task = resolve_notice(db, owner, accounts[0], extraction_id, data)
    except (ValueError, LookupError) as error:
        raise ApiError(409, "TASK_CHANGED", "Task changed. Refresh the queue and compare again.") from error
    db.commit()
    return {"task_id": task.id if task else None}
