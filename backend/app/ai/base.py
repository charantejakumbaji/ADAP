"""Common contract for extracting drafts from normalized messages."""

from abc import ABC, abstractmethod
from datetime import date
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.connectors import CommunicationItem

Category = Literal["assignment", "exam", "internship", "event", "scholarship"]


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    title: str | None
    category: Category | None
    action: str | None
    deadline_date: date | None
    eligibility_text: str | None
    evidence: list[str]


class DraftBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    candidates: list[Draft]


class ExtractionError(RuntimeError):
    """An error with a safe message for the caller."""


class SuspiciousNotice(ExtractionError):
    """A recognizable attempt to override instructions needs human inspection."""


_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|system)\s+(?:instructions|rules)\b",
    re.I,
)


class AIProvider(ABC):
    @property
    @abstractmethod
    def label(self) -> str:
        """Identify the provider used for the extraction."""

    def extract(self, item: CommunicationItem) -> Draft:
        return self._validated_drafts(item, multiple=False)[0]

    def extract_many(self, item: CommunicationItem) -> list[Draft]:
        return self._validated_drafts(item, multiple=True)

    def accepts(self, item: CommunicationItem) -> bool:
        return item.is_demo and item.source_type == "demo"

    def _validated_drafts(self, item: CommunicationItem, *, multiple: bool) -> list[Draft]:
        if not self.accepts(item):
            raise ExtractionError("The provider is unavailable for this message source.")
        if _OVERRIDE.search(item.subject) or _OVERRIDE.search(item.body_excerpt):
            raise SuspiciousNotice("Needs review. Possible instruction override blocked locally.")

        raw_json = self._extract_json(item, multiple=multiple)
        try:
            if multiple:
                drafts = DraftBatch.model_validate_json(raw_json).candidates
            else:
                drafts = [Draft.model_validate_json(raw_json)]
        except ValidationError:
            raise ExtractionError("Needs review. The provider returned invalid draft JSON.") from None

        if len(drafts) > 6:
            raise ExtractionError("Needs review. Too many drafts for one notice.")
        for draft in drafts:
            if not 1 <= len(draft.evidence) <= 6:
                raise ExtractionError("Needs review. The draft must have one to six source quotes.")
            if any(not quote.strip() or quote not in item.body_excerpt for quote in draft.evidence):
                raise ExtractionError("Needs review. A source quote did not match the notice.")
        return drafts

    @abstractmethod
    def _extract_json(self, item: CommunicationItem, *, multiple: bool) -> str:
        """Supply draft JSON for the shared validation step."""
