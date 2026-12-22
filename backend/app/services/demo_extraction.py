"""Deterministic extraction for known synthetic messages."""

from dataclasses import dataclass
from datetime import UTC, date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.ai.base import Category
from app.connectors import AttachmentMetadata, CommunicationItem
from app.connectors.mock import MESSAGES
from app.db.models import Communication

ReviewReason = Literal["date_unclear", "eligibility_unclear", "notice_changed"]


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)
    quote: str
    start: int
    end: int


class TaskCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)
    title: str
    category: Category
    action: str | None
    deadline_date: date | None
    date_text: str | None
    eligibility_text: str | None
    review_reasons: tuple[ReviewReason, ...]
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class Sample:
    category: Category
    action: str | None = None
    date_text: str | None = None
    eligibility: str | None = None
    deadline: date | None = None
    review: tuple[ReviewReason, ...] = ()


SAMPLES = {
    "Operating Systems assignment": Sample(
        "assignment", "Submit the process scheduling worksheet", "2027-01-08",
        deadline=date(2027, 1, 8),
    ),
    "Mid-semester exam timetable": Sample("exam", date_text="18 September", review=("date_unclear",)),
    "Monsoon Labs software internship": Sample(
        "internship", date_text="28 September at 5 pm IST",
        eligibility="third-year CSE or IT with CGPA 7.5 or above and no active backlogs",
        review=("date_unclear",),
    ),
    "48-hour campus hackathon": Sample(
        "event", date_text="15 September at 6 pm IST", eligibility="Teams of two to four",
        review=("date_unclear",),
    ),
    "Need-based engineering scholarship": Sample(
        "scholarship", review=("date_unclear", "eligibility_unclear"),
    ),
    "Robotics lab demo slots": Sample(
        "event", "Book a five-minute slot", "4 pm IST next Tuesday", review=("date_unclear",),
    ),
    "Monsoon Labs internship deadline extended": Sample(
        "internship", date_text="5 October at 5 pm IST", review=("date_unclear", "notice_changed"),
    ),
    "Makers club orientation cancelled": Sample("event", review=("notice_changed",)),
    "Makers club orientation": Sample("event", review=("date_unclear",)),
    "Monsoon Labs internship reminder": Sample("internship", review=("notice_changed",)),
}

FIXTURES = {f"[Demo] {message.subject}": message for message in MESSAGES if message.subject in SAMPLES}
LEGACY_ASSIGNMENT = "Submit the process scheduling worksheet by Friday at 8 pm IST."


def demo_item(message: Communication) -> CommunicationItem:
    """Rebuild the normalized input only from an already-authorized demo import."""
    if not message.is_demo:
        raise ValueError("Expected a synthetic import.")
    received = message.received_at
    return CommunicationItem(
        source_type="demo", source_account=message.account_id,
        external_message_id=message.external_message_id, thread_id=message.thread_id,
        sender=message.sender, subject=message.subject,
        received_at=received if received.tzinfo else received.replace(tzinfo=UTC),
        snippet=message.snippet, body_excerpt=message.body_excerpt, links=(),
        attachments=tuple(AttachmentMetadata(name=name) for name in message.attachment_names),
        content_hash=message.content_hash, is_demo=True,
    )


def extract_demo_task(item: CommunicationItem) -> TaskCandidate | None:
    """Return the expected output only for an unmodified synthetic fixture."""
    if not item.is_demo or item.source_type != "demo":
        return None
    fixture = FIXTURES.get(item.subject)
    if fixture is None or item.sender != fixture.sender:
        return None

    sample = SAMPLES[fixture.subject]
    if fixture.subject == "Operating Systems assignment" and item.body_excerpt == LEGACY_ASSIGNMENT:
        sample = Sample("assignment", sample.action, "Friday at 8 pm IST", review=("date_unclear",))
    elif item.body_excerpt != fixture.body:
        return None
    evidence = []
    for quote in (sample.action, sample.date_text, sample.eligibility):
        if quote:
            start = item.body_excerpt.find(quote)
            if start < 0:
                return None
            evidence.append(Evidence(quote=quote, start=start, end=start + len(quote)))
    if not evidence:
        quote = item.body_excerpt[:160]
        evidence.append(Evidence(quote=quote, start=0, end=len(quote)))
    return TaskCandidate(
        title=fixture.subject, category=sample.category, action=sample.action,
        deadline_date=sample.deadline, date_text=sample.date_text, eligibility_text=sample.eligibility,
        review_reasons=sample.review, evidence=tuple(evidence),
    )
