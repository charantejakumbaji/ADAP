"""Run the configured provider on the fixed synthetic workshop notice."""

import httpx
from pydantic import ValidationError

from app.ai.base import AIProvider, Draft, ExtractionError
from app.ai.config import AISettings, create_provider
from app.ai.review import review_draft
from app.ai.workshop import WORKSHOP_ANSWER, workshop_item


def workshop_errors(draft: Draft) -> list[str]:
    """Compare the validated draft with facts known for this one fixture."""
    facts = draft.model_dump(mode="json", exclude={"evidence"})
    errors = [field for field, value in WORKSHOP_ANSWER.items() if facts[field] != value]
    required_phrases = {
        "title": WORKSHOP_ANSWER["title"],
        "action": WORKSHOP_ANSWER["action"],
        "deadline": "12 February 2027",
        "eligibility": "will be announced later",
    }
    for field, phrase in required_phrases.items():
        if not any(phrase in quote for quote in draft.evidence):
            errors.append(f"{field} evidence")
    return errors


def run_check(provider: AIProvider) -> int:
    try:
        item = workshop_item()
        draft = provider.extract(item)
    except ExtractionError as error:
        print(error)
        return 1

    review = review_draft(item, draft)
    errors = workshop_errors(draft)
    if review.draft != draft:
        errors.extend(review.reasons)
    if errors:
        print("Needs review. Workshop check failed for " + ", ".join(errors) + ".")
        return 1

    print(f"PASS | Synthetic workshop | {provider.label} | {len(draft.evidence)} quotes verified")
    print(draft.model_dump_json(exclude={"evidence"}, indent=2))
    if draft.eligibility_text is None:
        print("Needs review: eligibility is unknown. No task saved.")
    return 0


def main() -> int:
    try:
        settings = AISettings()
    except ValidationError:
        print("Check the AI settings in backend/.env. Use AI_PROVIDER=mock or AI_PROVIDER=groq.")
        return 1

    with httpx.Client(timeout=30, trust_env=False) as client:
        try:
            provider = create_provider(settings, client)
        except ExtractionError as error:
            print(error)
            return 1
        return run_check(provider)


if __name__ == "__main__":
    raise SystemExit(main())
