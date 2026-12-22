"""Evidence checks use the original synthetic notice, independently of the answer key."""

from datetime import date

import httpx
import pytest
from pydantic import SecretStr

from app.ai.base import Draft, ExtractionError, SuspiciousNotice
from app.ai.evaluate import evaluate_review
from app.ai.groq import GroqProvider
from app.ai.mock import MockAIProvider
from app.ai.review import review_draft
from app.ai.samples import review_samples
from app.ai.workshop import workshop_item


CLOSE = "Registration closes on 12 February 2027."
EVENT = "The workshop takes place on 13 February 2027."
REGISTER = "Register for the workshop."
OPEN = "Open to all students."


def check_date(day, quote, *, source=CLOSE):
    item = workshop_item().model_copy(update={
        "body_excerpt": " ".join([REGISTER, source, EVENT, OPEN]),
    })
    draft = Draft(
        title="Campus Robotics Workshop", category="event", action="Register",
        deadline_date=date(2027, 2, day), eligibility_text=OPEN,
        evidence=[REGISTER, quote, OPEN],
    )
    return review_draft(item, draft)


def test_correct_registration_date_survives_review():
    result = check_date(12, CLOSE)
    assert result.draft.deadline_date == date(2027, 2, 12)
    assert not result.reasons


@pytest.mark.parametrize("quote,reason", [
    (CLOSE, "differs"),
    (EVENT, "deadline sentence"),
    ("12 February 2027", "deadline sentence"),
])
def test_real_quote_alone_cannot_confirm_wrong_date(quote, reason):
    result = check_date(13, quote)
    assert result.draft.deadline_date is None
    assert reason in result.reasons["deadline"]
    assert quote in result.draft.evidence


@pytest.mark.parametrize("wording", [
    "Registration closes next Tuesday.",
    "Registration closes on 12 February.",
    "Registration closes on 12/02/2027.",
    "Registration closes on 30 February 2027.",
    "Registration closes on 12 February 2027 at 5 pm IST.",
    CLOSE + " Registration closes on 14 February 2027.",
    CLOSE + " The deadline has been extended.",
])
def test_unsupported_or_conflicting_date_stays_unresolved(wording):
    result = check_date(12, wording, source=wording)
    assert result.draft.deadline_date is None
    assert "deadline" in result.reasons
    assert wording in result.draft.evidence


def test_unsupported_fields_are_removed_with_reasons():
    item = workshop_item()
    draft = MockAIProvider().extract(item).model_copy(update={
        "title": "Invented title", "category": "exam", "action": "Submit",
        "eligibility_text": "Open to all",
    })
    result = review_draft(item, draft)
    assert {"title", "category", "action", "eligibility"} <= result.reasons.keys()
    assert result.draft.action is None
    assert result.draft.eligibility_text is None
    assert result.draft.title is None
    assert result.draft.category is None


def test_each_lab_action_must_keep_its_own_deadline():
    provider = MockAIProvider()
    item = next(item for item in review_samples() if "Lab" in item.subject)
    submit, upload = provider.extract_many(item)
    assert not review_draft(item, submit).reasons
    assert not review_draft(item, upload).reasons
    swapped = submit.model_copy(update={"deadline_date": upload.deadline_date})
    assert review_draft(item, swapped).draft.deadline_date is None


def test_review_examples_offline(capsys):
    assert evaluate_review(MockAIProvider()) == 0
    output = capsys.readouterr().out
    assert "Lab assignments | 2 drafts" in output
    assert "Campus shop sale | 0 drafts" in output
    assert "blocked locally" in output
    assert "Confirmed 2027-02-12" in output
    assert "Feb 13 + deadline quote | The extracted date differs" in output
    assert "Feb 13 + event quote | The evidence does not include" in output


def test_instruction_override_and_unapproved_data_never_reach_http():
    def reject(request):
        pytest.fail("Unexpected request")

    with httpx.Client(transport=httpx.MockTransport(reject)) as client:
        groq = GroqProvider(SecretStr("offline"), client)
        hostile = next(item for item in review_samples() if "Untrusted" in item.subject)
        with pytest.raises(SuspiciousNotice):
            groq.extract_many(hostile)
        for update in ({"source_type": "gmail"}, {"is_demo": False}, {"body_excerpt": "changed"}):
            with pytest.raises(ExtractionError):
                groq.extract_many(next(review_samples()).model_copy(update=update))


def test_bad_second_draft_rejects_whole_response():
    item = next(review_samples())
    valid = MockAIProvider().extract_many(item)[0].model_dump(mode="json")

    def reply(request):
        import json

        content = json.dumps({"candidates": [valid, {**valid, "evidence": ["invented"]}]})
        choice = {"finish_reason": "stop", "message": {"content": content}}
        return httpx.Response(200, json={"choices": [choice]})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        with pytest.raises(ExtractionError, match="quote"):
            GroqProvider(SecretStr("offline"), client).extract_many(item)
