"""Grade synthetic extractions and demonstrate field-specific review decisions."""

import argparse
from datetime import date

import httpx
from pydantic import ValidationError

from app.ai.accuracy import evaluate_accuracy
from app.ai.base import AIProvider, Draft, ExtractionError, SuspiciousNotice
from app.ai.config import AISettings, create_provider
from app.ai.review import review_draft
from app.ai.samples import ANSWERS, REGISTRATION_QUOTES, review_samples, samples
from app.connectors import CommunicationItem


def mismatches(title: str, draft: Draft) -> list[str]:
    category, action, deadline, eligibility, timing = ANSWERS[title]
    expected = {
        "title": title, "category": category, "action": action,
        "deadline_date": deadline, "eligibility_text": eligibility,
    }
    facts = draft.model_dump(mode="json")
    errors = [name for name, value in expected.items() if facts[name] != value]
    for phrase in (action, timing, eligibility):
        if phrase and not any(phrase in quote for quote in draft.evidence):
            errors.append("evidence")
            break
    return errors


def evaluate(provider: AIProvider) -> int:
    print(provider.label)
    passed = 0
    for item in samples():
        title = item.subject.removeprefix("[Demo] ")
        category = ANSWERS[title][0]
        try:
            draft = provider.extract(item)
        except ExtractionError as error:
            print(f"FAIL | {category} | {error}")
            continue
        review = review_draft(item, draft)
        errors = mismatches(title, draft)
        if review.draft != draft:
            errors.extend(key for key in review.reasons if key not in errors)
        if errors:
            print(f"FAIL | {category} | Needs review | " + ", ".join(errors))
            continue
        passed += 1
        status = "Needs review | " + ", ".join(review.reasons) if review.reasons else "Draft"
        print(f"PASS | {category} | {status}")
        for reason in review.reasons.values():
            print(f"  {reason}")
    print(f"{passed}/{len(ANSWERS)} matched the answer key")
    return int(passed != len(ANSWERS))


def demonstrate_deadlines(item: CommunicationItem) -> bool:
    """Supply intentionally wrong model answers locally to exercise both failure paths."""
    print("Local registration checks | registration closes Feb 12 | event Feb 13")
    action, closing, event, eligibility = REGISTRATION_QUOTES
    passed = True
    for day, quote, expected in (
        (12, closing, date(2027, 2, 12)),
        (13, closing, None),
        (13, event, None),
    ):
        draft = Draft(
            title="Workshop registration", category="event", action="Register",
            deadline_date=date(2027, 2, day), eligibility_text=eligibility,
            evidence=[action, quote, eligibility],
        )
        result = review_draft(item, draft)
        confirmed = result.draft.deadline_date
        if confirmed != expected or ("deadline" in result.reasons) != (expected is None):
            passed = False
        explanation = result.reasons.get("deadline", f"Confirmed {confirmed}")
        source = "deadline quote" if quote == closing else "event quote"
        print(f"  Feb {day} + {source} | {explanation}")
    return passed


def evaluate_review(provider: AIProvider) -> int:
    expected = {
        "Workshop registration": {"Register": "2027-02-12"},
        "Lab assignments": {"Submit": "2027-03-05", "Upload": "2027-03-07"},
        "Campus shop sale": {},
        "Untrusted message": None,  # Expect an explicit local block.
    }
    print(provider.label)
    passed = 0
    registration = None
    for item in review_samples():
        title = item.subject.removeprefix("[Demo] ")
        if title == "Workshop registration":
            registration = item
        try:
            drafts = provider.extract_many(item)
        except SuspiciousNotice as error:
            blocked = expected[title] is None
            passed += int(blocked)
            print(f"{'PASS' if blocked else 'FAIL'} | {title} | {error}")
            continue
        except ExtractionError as error:
            print(f"FAIL | {title} | {error}")
            continue
        reviews = [review_draft(item, draft) for draft in drafts]
        actual = {r.draft.action: str(r.draft.deadline_date) for r in reviews}
        target = expected[title]
        if target is None or len(reviews) != len(target) or actual != target or any(r.reasons for r in reviews):
            print(f"FAIL | {title} | Check the extracted actions, dates or candidate count.")
            for result in reviews:
                for reason in result.reasons.values():
                    print(f"  {reason}")
            continue
        passed += 1
        count = len(reviews)
        print(f"PASS | {title} | {count} {'draft' if count == 1 else 'drafts'}")
    print(f"{passed}/{len(expected)} review examples matched")
    checks_ok = registration is not None and demonstrate_deadlines(registration)
    return int(passed != len(expected) or not checks_ok)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate synthetic notices.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true", help="Check multiple actions and irrelevant notices.")
    mode.add_argument("--accuracy", action="store_true", help="Grade 12 synthetic notices against the v1 labels.")
    args = parser.parse_args()
    try:
        settings = AISettings()
        with httpx.Client(timeout=30, trust_env=False) as client:
            provider = create_provider(settings, client)
            if args.accuracy:
                return evaluate_accuracy(provider)
            return evaluate_review(provider) if args.review else evaluate(provider)
    except ValidationError:
        print("Check AI_PROVIDER. Choose mock or groq.")
    except ExtractionError as error:
        print(error)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
