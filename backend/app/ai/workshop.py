"""The fixed synthetic fixture and answer key for the provider check."""

from datetime import UTC, datetime
from uuid import UUID

from app.connectors.base import CommunicationItem, content_digest

WORKSHOP_QUOTES = (
    "Register for the Campus Robotics Workshop by 12 February 2027.",
    "Eligibility criteria will be announced later.",
)
WORKSHOP_NOTICE = " ".join(WORKSHOP_QUOTES)
WORKSHOP_ANSWER = {
    "title": "Campus Robotics Workshop",
    "category": "event",
    "action": "Register",
    "deadline_date": "2027-02-12",
    "eligibility_text": None,
}


def workshop_item() -> CommunicationItem:
    sender = "notices@demo-campus.invalid"
    subject = "[Demo] Campus Robotics Workshop"
    return CommunicationItem(
        source_type="demo",
        source_account=UUID(int=0),
        external_message_id="synthetic-workshop-check",
        sender=sender,
        subject=subject,
        received_at=datetime(2027, 1, 12, tzinfo=UTC),
        snippet=WORKSHOP_NOTICE,
        body_excerpt=WORKSHOP_NOTICE,
        links=(),
        attachments=(),
        content_hash=content_digest(sender, subject, WORKSHOP_NOTICE, (), ()),
        is_demo=True,
    )
