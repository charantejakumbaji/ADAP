"""Check extracted facts against the notice, independently of the test answers."""

import re
from dataclasses import dataclass
from datetime import date, datetime

from app.ai.base import Draft
from app.connectors import CommunicationItem


@dataclass
class Review:
    draft: Draft
    reasons: dict[str, str]


_ACTION = re.compile(r"^(?:please )?(register|submit|upload|book|apply|complete|pay|return)\b", re.I)
_DEADLINE = re.compile(
    r"^(?:(?:registration|applications?|submissions?) (?:closes?|ends?)(?: on)?"
    r"|(?:the )?(?:(?:registration|application|submission) )?deadline(?: is|:)?"
    r"|(?:please )?(?:register|submit|upload|book|apply|complete|pay|return)\b[^.!?]*? (?:by|before))"
    r"\s+(.+?)[.!]?$", re.I,
)
_CATEGORY = {
    "assignment": r"\b(assignments?|worksheet|homework)\b",
    "event": r"\b(workshop|seminar|event|hackathon|demo slots|webinar|orientation)\b",
    "internship": r"\binternships?\b",
    "scholarship": r"\bscholarships?\b",
    "exam": r"\b(exam|examination|quiz)\b",
}


def _parse_date(text: str) -> date | None:
    # Only complete date-only expressions are supported. Never supply a missing year.
    for pattern in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _deadline_problem(draft: Draft, sentences: list[str], cited: list[str]) -> str | None:
    # Look at whole sentences to avoid accepting a fragment taken out of context.
    if any(re.search(r"\b(extended|postponed|cancelled|rescheduled|revised)\b", s, re.I) for s in sentences):
        return "Confirm the latest date because the notice describes a change."
    deadlines = {s: m[1] for s in sentences if (m := _DEADLINE.fullmatch(s))}
    if not deadlines:
        return "A clear deadline could not be identified."
    # A notice may contain a separate deadline for each action.
    if len(deadlines) > 1 and draft.action:
        matching = {
            s: value for s, value in deadlines.items()
            if (verb := _ACTION.match(s)) and verb[1].casefold() == draft.action.casefold()
        }
        if len(matching) == 1 and all(_ACTION.match(s) for s in deadlines):
            deadlines = matching
    if len(deadlines) != 1:
        return "Several deadlines could apply. Confirm the date for this action."
    sentence, wording = next(iter(deadlines.items()))
    if sentence not in cited:
        return "The evidence does not include the deadline sentence."
    if (verb := _ACTION.match(sentence)) and draft.action and verb[1].casefold() != draft.action.casefold():
        return "The quoted deadline belongs to a different action."
    if draft.action:
        action = draft.action.lower()
        if sentence.lower().startswith("registration ") and action != "register":
            return "The quoted date is for registration."
        if sentence.lower().startswith("application") and action != "apply":
            return "The quoted date is for applications."
    parsed = _parse_date(wording)
    if parsed is None:
        return "Confirm the date and year from the original wording, including any time."
    if draft.deadline_date is None:
        return "The extracted deadline is missing."
    if parsed != draft.deadline_date:
        return "The extracted date differs from the quoted deadline."
    return None


def review_draft(item: CommunicationItem, draft: Draft) -> Review:
    """Keep verified quotes and clear unsupported fields in a new draft."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", item.body_excerpt.strip())
    quotes = [q for q in draft.evidence if q.strip() and q in item.body_excerpt]
    cited = [s for s in sentences if s and any(s in q for q in quotes)]
    reasons = {}
    if len(quotes) != len(draft.evidence) or not quotes:
        reasons["evidence"] = "Check the source quotes."
    subject = item.subject.removeprefix("[Demo] ")
    if not draft.title or not draft.title.strip() or (
        draft.title != subject and not any(draft.title in s for s in cited)
    ):
        reasons["title"] = "Confirm the activity name against the subject or quoted text."
    if not draft.category or not re.search(_CATEGORY[draft.category], " ".join([subject, *cited]), re.I):
        reasons["category"] = "The subject and quotes do not support this category."
    verbs = [m[1] for s in cited if (m := _ACTION.match(s))]
    if draft.action not in verbs:
        reasons["action"] = "Confirm which action the notice asks you to take."
    if problem := _deadline_problem(draft, sentences, cited):
        reasons["deadline"] = problem

    # A direct assignment normally applies to the recipient. Explicit restrictions override this.
    direct = draft.category == "assignment" and "category" not in reasons and draft.action in verbs
    eligibility = draft.eligibility_text
    if eligibility:
        supported = any(
            eligibility.strip().rstrip(".") == re.sub(
                r"^(?:Eligible students are in |Eligibility: )", "", s, flags=re.I
            ).rstrip(".")
            and re.match(r"^(?:Eligible students are in |Eligibility: |Open to all\b)", s, re.I)
            and not re.search(r"announced|pending|confirmed later|TBD", s, re.I)
            for s in cited
        )
        if not supported:
            reasons["eligibility"] = "Check the full participation requirements."
    elif not direct or re.search(r"\b(eligible|eligibility|only|restricted|CGPA)\b", item.body_excerpt, re.I):
        reasons["eligibility"] = "Participation requirements are unclear."

    updates = {"evidence": quotes}
    for field in ("title", "category", "action", "deadline", "eligibility"):
        if field in reasons:
            name = {"deadline": "deadline_date", "eligibility": "eligibility_text"}.get(field, field)
            updates[name] = None
    return Review(draft.model_copy(update=updates), reasons)
