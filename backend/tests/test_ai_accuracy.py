"""Regression checks for the accuracy denominators and isolation of the answer key."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.ai.accuracy import FIELDS, describe, evaluate_accuracy, grade, ratio
from app.ai.base import ExtractionError
from app.ai.benchmark import BENCHMARK_NOTICES, CASES
from app.ai.groq import GroqProvider
from app.ai.mock import MockAIProvider
from app.ai.samples import synthetic_items


def test_mock_exercises_all_labels_and_discloses_answer_replay(capsys):
    assert evaluate_accuracy(MockAIProvider()) == 0
    output = capsys.readouterr().out
    assert "Mock copies the answer key" in output
    assert "All fields | 50/50" in output
    assert "Correctly ignored | 2/2" in output
    assert "Required reviews caught | 5/5" in output
    assert "Ready tasks accepted | 5/5" in output
    assert "deadline_date provided | 6/6" in output
    assert "deadline_date expected null | 4/4" in output


def test_scoring_errors_and_review_are_independent(capsys):
    class ImperfectMock(MockAIProvider):
        def extract_many(self, item):
            drafts = super().extract_many(item)
            if item.subject.endswith(CASES[0].subject):
                # Python will clear this value. The model still loses one field.
                return [drafts[0].model_copy(update={"eligibility_text": "made up"})]
            if item.subject.endswith(CASES[1].subject):
                return []
            if item.subject.endswith(CASES[2].subject):
                return drafts * 2
            if item.subject.endswith(CASES[3].subject):
                raise ExtractionError("Provider unavailable")
            if item.subject.endswith(CASES[-1].subject):
                raise ExtractionError("Invalid response")
            return drafts

    assert evaluate_accuracy(ImperfectMock()) == 1
    output = capsys.readouterr().out
    assert "eligibility_text | 6/10 (60.0%)" in output
    assert "All fields | 34/50 (68.0%)" in output
    assert "Correctly ignored | 1/2" in output
    assert "Exact notices including negatives | 7/12" in output
    assert "Extra reviews | 1" in output
    assert "Missed tasks | 1" in output
    assert "False positive notices | 0" in output
    assert "Review unavailable | 3" in output
    assert "Extraction failures | 2" in output


def test_false_positive_is_counted_outside_field_denominator():
    items = list(synthetic_items(BENCHMARK_NOTICES, "test"))
    draft = MockAIProvider().extract_many(items[0])
    score = grade(CASES[-1], items[-1], draft)
    assert not score.exact and score.count == 1
    assert "false positive" in describe(score)
    assert grade(CASES[0], items[0], []).wrong == FIELDS
    assert ratio(0, 0) == "n/a (0 cases)"


def test_groq_receives_only_approved_input_and_no_labels():
    requests = []

    def capture(request):
        requests.append(json.loads(request.content))
        message = {"content": '{"candidates":[]}'}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": message}]})

    item = next(synthetic_items(BENCHMARK_NOTICES, "test"))
    with httpx.Client(transport=httpx.MockTransport(capture)) as client:
        provider = GroqProvider(SecretStr("offline"), client)
        provider.extract_many(item)
        for update in ({"is_demo": False}, {"source_type": "gmail"}, {"body_excerpt": "altered"}):
            with pytest.raises(ExtractionError):
                provider.extract_many(item.model_copy(update=update))

    assert len(requests) == 1
    messages = requests[0]["messages"]
    assert messages[1]["content"] == f"Subject: {CASES[0].subject}\nBody: {CASES[0].body}"
    assert CASES[0].expected.deadline_date not in json.dumps(requests[0])
    assert "needs_review" not in json.dumps(requests[0])
