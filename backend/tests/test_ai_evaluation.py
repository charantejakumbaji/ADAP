from datetime import date

import pytest

from app.ai.base import ExtractionError
from app.ai.evaluate import evaluate, mismatches
from app.ai.mock import MockAIProvider
from app.ai.samples import samples


def test_offline_review_outcomes(capsys):
    assert evaluate(MockAIProvider()) == 0
    output = capsys.readouterr().out
    assert "4/4" in output
    assert "assignment | Draft" in output
    assert "internship | Needs review | action, deadline" in output
    assert "scholarship | Needs review | action, deadline, eligibility" in output
    assert "event | Needs review | deadline, eligibility" in output


def test_relative_date_keeps_source_and_rejects_a_guessed_day():
    item = next(item for item in samples() if "Robotics" in item.subject)
    draft = MockAIProvider().extract(item)
    assert draft.deadline_date is None
    assert "next Tuesday" in draft.evidence[0]
    guessed = draft.model_copy(update={"deadline_date": date(2027, 1, 12)})
    assert mismatches("Robotics lab demo slots", guessed) == ["deadline_date"]


@pytest.mark.parametrize("field", ["subject", "body_excerpt"])
def test_only_approved_synthetic_pairs_are_accepted(field):
    item = next(samples())
    changed = item.model_copy(update={field: "Altered notice"})
    with pytest.raises(ExtractionError, match="synthetic"):
        MockAIProvider().extract(changed)
