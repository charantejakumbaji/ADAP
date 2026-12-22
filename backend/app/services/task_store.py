"""Save demo results in the caller's transaction while the sync holds its inbox lock."""

from datetime import UTC, date, datetime, timedelta
from time import monotonic

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.ai.base import ExtractionError, SuspiciousNotice
from app.ai.mock import MockAIProvider
from app.ai.review import Review, review_draft
from app.ai.samples import REVIEW_NOTICES
from app.connectors import CommunicationItem
from app.db.models import AIRun, Communication, Extraction, SyncRun, Task, TaskRevision
from app.services.demo_extraction import FIXTURES, demo_item

DEMO_SUBJECTS = set(FIXTURES) | {f"[Demo] {title}" for title in REVIEW_NOTICES}
DEMO_SUBJECTS.add("[Demo] Example of untrusted email text")
KINDS = {
    "assignment": "task", "exam": "event", "event": "event",
    "internship": "opportunity", "scholarship": "opportunity",
}


def save_demo_imports(db: Session, sync: SyncRun) -> None:
    """Also pick up previously imported demo notices on the first sync after upgrade."""
    if not sync.is_demo or not inspect(db.connection()).has_table("ai_runs"):
        return
    done = select(AIRun.id).where(
        AIRun.user_id == sync.user_id, AIRun.account_id == sync.account_id,
        AIRun.communication_id == Communication.id, AIRun.status.in_(("success", "blocked")),
    ).exists()
    messages = db.scalars(select(Communication).where(
        Communication.user_id == sync.user_id, Communication.account_id == sync.account_id,
        Communication.is_demo.is_(True), Communication.subject.in_(DEMO_SUBJECTS), ~done,
    ).order_by(Communication.received_at, Communication.id))
    for message in messages:
        _record_attempt(db, sync, message)


def _record_attempt(db: Session, sync: SyncRun, message: Communication) -> None:
    started = monotonic()
    run = AIRun(
        user_id=sync.user_id, account_id=sync.account_id, communication_id=message.id,
        sync_run_id=sync.id, provider="mock", model="synthetic-fixtures",
        schema_version="draft-batch-v1", prompt_version="mock-v1",
        status="running", started_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    try:
        # Demo inboxes always use the offline provider, independent of CLI settings.
        item = demo_item(message)
        drafts = MockAIProvider().extract_many(item)
        reviews = [review_draft(item, draft) for draft in drafts]
        save_candidates(db, run, item, reviews)
    except SuspiciousNotice:
        run.status, run.error_code = "blocked", "UNTRUSTED_INSTRUCTIONS"
    except TimeoutError:
        run.status, run.error_code = "timeout", "PROVIDER_TIMEOUT"
    except (ExtractionError, ValueError):
        run.status, run.error_code = "invalid_output", "INVALID_EXTRACTION"
    else:
        run.status = "success"
    run.finished_at = datetime.now(UTC)
    run.duration_ms = int((monotonic() - started) * 1000)


def save_candidates(db: Session, run: AIRun, item: CommunicationItem, reviews: list[Review]) -> None:
    """Roll back every candidate together if any value fails storage validation."""
    with db.begin_nested():
        for ordinal, result in enumerate(reviews):
            _save_candidate(db, run, item, ordinal, result)


def _save_candidate(db: Session, run: AIRun, item: CommunicationItem, ordinal: int, result: Review):
    draft = result.draft
    if any(value and len(value) > 500 for value in (draft.title, draft.action, draft.eligibility_text)):
        raise ValueError("Oversized task field.")
    facts = draft.model_dump(mode="json", exclude={"evidence"})
    facts["review_reasons"] = result.reasons
    # Reference the original bounded excerpt by offsets. Never duplicate the body.
    evidence = []
    for quote in draft.evidence:
        start = item.body_excerpt.index(quote)
        evidence.append({"start": start, "end": start + len(quote)})
    extraction = Extraction(
        user_id=run.user_id, account_id=run.account_id, ai_run_id=run.id, ordinal=ordinal,
        facts=facts, evidence=evidence, evidence_expires_at=run.started_at + timedelta(hours=24),
        disposition="pending",
    )
    db.add(extraction)
    # Only an explicit student confirmation may associate a change with an older task.
    if item.subject.lower().endswith(" cancelled"):
        extraction.resolution_reason = "CONFIRM_CANCELLATION"
        return
    if item.subject.lower().endswith(" extended"):
        extraction.resolution_reason = "CONFIRM_EXTENSION"
        return
    if item.subject == "[Demo] Monsoon Labs internship reminder":
        extraction.resolution_reason = "CONFIRM_DUPLICATE"
        return
    if not draft.title or not draft.category:
        extraction.resolution_reason = "MISSING_TASK_DETAILS"
        return

    # Exact replay of the same synthetic content and candidate position in this inbox.
    # A changed notice has a different hash and cannot overwrite student corrections.
    identity = f"{item.content_hash}:{ordinal}"
    task = db.scalar(select(Task).where(
        Task.user_id == run.user_id, Task.account_id == run.account_id, Task.identity_key == identity,
    ))
    if task is None:
        create_from_extraction(db, extraction, identity=identity)
    else:
        extraction.task_id = task.id
        extraction.disposition = "linked"
        extraction.resolution_reason = "EXACT_DUPLICATE"


def create_from_extraction(db: Session, extraction: Extraction, *, identity: str | None = None) -> Task:
    """Both sync and an explicit 'keep separate' decision start with the saved facts."""
    facts = extraction.facts
    category = facts["category"]
    separate = identity is None
    cancelled = extraction.resolution_reason == "CONFIRM_CANCELLATION"
    task = Task(
        user_id=extraction.user_id, account_id=extraction.account_id, identity_key=identity,
        kind=KINDS[category], title=facts["title"], action=facts["action"],
        deadline_date=date.fromisoformat(facts["deadline_date"]) if facts["deadline_date"] else None,
        deadline_state="date_only" if facts["deadline_date"] else "unclear",
        notice_state="cancelled" if cancelled else "active",
        review_reasons=list(facts["review_reasons"]), tags=[category],
        audience={"eligibility_text": facts["eligibility_text"]} if facts["eligibility_text"] else {},
    )
    db.add(task)
    db.flush()
    extraction.task_id = task.id
    extraction.disposition = "linked"
    extraction.resolution_reason = "KEPT_SEPARATE" if separate else "CREATED"
    db.flush()
    initial = {
        "title": task.title, "kind": task.kind, "action": task.action,
        "progress": task.progress, "notice_state": task.notice_state,
        "review_reasons": task.review_reasons, "audience": task.audience, "tags": task.tags,
        "deadline_state": task.deadline_state, "deadline_date": facts["deadline_date"],
    }
    db.add(TaskRevision(
        user_id=task.user_id, account_id=task.account_id, task_id=task.id, version=1,
        extraction_id=extraction.id, actor="student" if separate else "system", change_type="created",
        changed_fields={name: {"old": None, "new": value} for name, value in initial.items()},
        reason_code="KEPT_SEPARATE" if separate else "NEW_NOTICE",
    ))
    return task
