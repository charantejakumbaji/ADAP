"""Offline provider for the workshop exercise."""

import json

from app.ai.base import AIProvider, ExtractionError
from app.ai.benchmark import BENCHMARK_NOTICES, CASES
from app.ai.samples import ANSWERS, MANUAL_ANSWERS, REVIEW_NOTICES, approved_title
from app.ai.workshop import WORKSHOP_ANSWER, WORKSHOP_NOTICE, WORKSHOP_QUOTES
from app.connectors import CommunicationItem
from app.services.demo_extraction import LEGACY_ASSIGNMENT, extract_demo_task


class MockAIProvider(AIProvider):
    @property
    def label(self) -> str:
        return "Mock (offline)"

    def _extract_json(self, item: CommunicationItem, *, multiple: bool) -> str:
        # The inbox also contains legacy examples outside the provider experiments.
        if multiple:
            sample = extract_demo_task(item)
            if sample and (sample.title not in ANSWERS or item.body_excerpt == LEGACY_ASSIGNMENT):
                return json.dumps({"candidates": [{
                    "title": sample.title, "category": sample.category, "action": sample.action,
                    "deadline_date": sample.deadline_date.isoformat() if sample.deadline_date else None,
                    "eligibility_text": sample.eligibility_text, "evidence": [item.body_excerpt],
                }]})
        title = approved_title(item)
        if title in MANUAL_ANSWERS:
            if not multiple:
                raise ExtractionError("Use the inbox extraction for this example.")
            answer = MANUAL_ANSWERS[title]
            if answer is None:
                return json.dumps({"candidates": []})
            category, action, deadline = answer
            return json.dumps({"candidates": [{
                "title": title, "category": category, "action": action, "deadline_date": deadline,
                "eligibility_text": None, "evidence": [item.body_excerpt],
            }]})
        if title in BENCHMARK_NOTICES:
            if not multiple:
                raise ExtractionError("Use the accuracy check for this example.")
            expected = next(case.expected for case in CASES if case.subject == title)
            candidates = []
            if expected:
                candidates.append({
                    "title": title, "category": expected.category, "action": expected.action,
                    "deadline_date": expected.deadline_date, "eligibility_text": expected.eligibility_text,
                    "evidence": [item.body_excerpt],
                })
            return json.dumps({"candidates": candidates})
        if title in REVIEW_NOTICES:
            if not multiple:
                raise ExtractionError("Use the multi-task check for this example.")
            return json.dumps({"candidates": _review_examples(title, item.body_excerpt)})
        if item.body_excerpt == WORKSHOP_NOTICE:
            draft = {**WORKSHOP_ANSWER, "evidence": WORKSHOP_QUOTES}
        else:
            category, action, deadline, eligibility, _ = ANSWERS[title]
            draft = {
                "title": title, "category": category, "action": action,
                "deadline_date": deadline, "eligibility_text": eligibility,
                "evidence": [item.body_excerpt],
            }
        return json.dumps({"candidates": [draft]} if multiple else draft)


def _review_examples(title: str, body: str) -> list[dict]:
    if title == "Workshop registration":
        return [{
            "title": title, "category": "event", "action": "Register",
            "deadline_date": "2027-02-12", "eligibility_text": "Open to all students",
            "evidence": [body],
        }]
    if title == "Lab assignments":
        return [
            {"title": title, "category": "assignment", "action": verb,
             "deadline_date": deadline, "eligibility_text": None, "evidence": [sentence]}
            for verb, deadline, sentence in (
                ("Submit", "2027-03-05", "Submit the worksheet by 2027-03-05."),
                ("Upload", "2027-03-07", "Upload the lab report by 2027-03-07."),
            )
        ]
    return []
