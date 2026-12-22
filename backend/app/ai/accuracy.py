"""Grade the fixed Stage 3.5 set without exposing prompts, raw answers or keys."""

from dataclasses import dataclass
from time import monotonic, sleep

from app.ai.base import AIProvider, Draft, ExtractionError
from app.ai.benchmark import BENCHMARK_NOTICES, CASES, Case
from app.ai.mock import MockAIProvider
from app.ai.review import review_draft
from app.ai.samples import synthetic_items
from app.connectors import CommunicationItem

FIELDS = ("title", "category", "action", "deadline_date", "eligibility_text")


@dataclass(frozen=True)
class Score:
    case: Case
    count: int | None  # None means extraction failed. Zero is a valid response.
    wrong: tuple[str, ...]
    review: bool | None = None

    @property
    def exact(self) -> bool:
        return self.count == int(self.case.expected is not None) and not self.wrong


def _eligibility(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().removeprefix("Eligibility:").strip().removesuffix(".")


def grade(case: Case, item: CommunicationItem, drafts: list[Draft] | None) -> Score:
    count = None if drafts is None else len(drafts)
    if case.expected is None:
        return Score(case, count, ())
    # Each positive case expects one task. Never cherry-pick the best candidate.
    if drafts is None or len(drafts) != 1:
        return Score(case, count, FIELDS)

    draft = drafts[0]
    actual = draft.model_dump(mode="json")
    actual["eligibility_text"] = _eligibility(actual["eligibility_text"])
    expected = {
        "title": case.subject,
        "category": case.expected.category,
        "action": case.expected.action,
        "deadline_date": case.expected.deadline_date,
        "eligibility_text": _eligibility(case.expected.eligibility_text),
    }
    # Grade the extracted values before Python clears unsupported fields.
    wrong = tuple(field for field in FIELDS if actual[field] != expected[field])
    review = review_draft(item, draft)
    return Score(case, count, wrong, bool(review.reasons))


def ratio(correct: int, total: int) -> str:
    if total == 0:
        return "n/a (0 cases)"
    return f"{correct}/{total} ({100 * correct / total:.1f}%)"


def describe(score: Score) -> str:
    if score.count is None:
        return "extraction failed"
    if score.case.expected is None and score.count:
        return "false positive | expected zero drafts"
    if score.case.expected is not None and score.count == 0:
        return "missed task | expected one draft"
    if score.count != int(score.case.expected is not None):
        return f"unexpected count | {score.count} drafts for one task"
    if score.case.expected is None:
        return "correctly ignored"
    fields = "wrong fields: " + ", ".join(score.wrong) if score.wrong else "all fields correct"
    if score.review != score.case.expected.needs_review:
        return fields + (" | extra review" if score.review else " | missed review")
    return fields + (" | review expected" if score.review else " | ready as expected")


def report(scores: list[Score]) -> None:
    tasks = [s for s in scores if s.case.expected is not None]
    negatives = [s for s in scores if s.case.expected is None]
    for field in FIELDS:
        correct = sum(field not in s.wrong for s in tasks)
        print(f"{field} | {ratio(correct, len(tasks))}")
    matches = sum(len(FIELDS) - len(s.wrong) for s in tasks)
    print("All fields |", ratio(matches, len(tasks) * len(FIELDS)))
    print("All five fields right on one task |", ratio(sum(s.exact for s in tasks), len(tasks)))
    print("Correctly ignored |", ratio(sum(s.exact for s in negatives), len(negatives)))
    print("False positive notices |", sum(bool(s.count) for s in negatives))
    print("Missed tasks |", sum(s.count == 0 for s in tasks))
    print("Exact notices including negatives |", ratio(sum(s.exact for s in scores), len(scores)))

    for field in ("deadline_date", "eligibility_text"):
        for present in (True, False):
            subset = [s for s in tasks if (getattr(s.case.expected, field) is not None) == present]
            correct = sum(field not in s.wrong for s in subset)
            print(field, "provided" if present else "expected null", "|", ratio(correct, len(subset)))

    needs_review = [s for s in tasks if s.case.expected.needs_review]
    ready = [s for s in tasks if not s.case.expected.needs_review]
    print("Required reviews caught |", ratio(sum(s.review is True for s in needs_review), len(needs_review)))
    print("Ready tasks accepted |", ratio(sum(s.review is False for s in ready), len(ready)))
    print("Missed reviews |", sum(s.review is False for s in needs_review))
    print("Extra reviews |", sum(s.review is True for s in ready))
    print("Review unavailable |", sum(s.review is None for s in tasks))
    print("Extraction failures |", sum(s.count is None for s in scores))


def evaluate_accuracy(provider: AIProvider) -> int:
    offline = isinstance(provider, MockAIProvider)
    print("Stage 3.5 v1 |", provider.label, flush=True)
    if offline:
        print("Scoring self-test only. Mock copies the answer key.")
    scores = []
    items = synthetic_items(BENCHMARK_NOTICES, "accuracy-v1")
    next_request = monotonic()
    for case, item in zip(CASES, items, strict=True):
        # Space hosted requests to reduce the chance of hitting per-minute quotas.
        if not offline:
            sleep(max(0, next_request - monotonic()))
            next_request = monotonic() + 9
        try:
            drafts = provider.extract_many(item)
        except ExtractionError as error:
            print(case.code, "|", error)
            drafts = None
        score = grade(case, item, drafts)
        scores.append(score)
        print(case.code, "|", describe(score), flush=True)
    report(scores)
    # Prediction mistakes are measurements. An incomplete run signals a command error.
    return int(any(s.count is None for s in scores))
