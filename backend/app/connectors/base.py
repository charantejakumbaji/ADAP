"""The private contract shared by mailbox connectors and the sync service."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from json import dumps
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints


MessageId = Annotated[str, StringConstraints(min_length=1, max_length=255)]


class AttachmentMetadata(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    name: str = Field(min_length=1, max_length=255)


class CommunicationItem(BaseModel):
    """Small, untrusted message projection. Never hold full bodies or attachments."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    source_type: str = Field(min_length=1, max_length=32)
    source_account: UUID
    external_message_id: MessageId
    thread_id: MessageId | None = None
    sender: str = Field(max_length=320)
    subject: str = Field(max_length=500)
    received_at: AwareDatetime
    snippet: str = Field(max_length=500)
    body_excerpt: str = Field(max_length=4000)
    links: tuple[Annotated[str, StringConstraints(max_length=1000)], ...] = Field(max_length=12)
    attachments: tuple[AttachmentMetadata, ...] = Field(max_length=20)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    is_demo: bool


@dataclass(frozen=True)
class SyncBatch:
    items: tuple[CommunicationItem, ...]
    history_id: str | None
    mode: Literal["initial", "incremental", "resync"]
    truncated: bool = False
    failed_count: int = 0
    seen_count: int = 0
    error_code: str | None = None
    retryable: bool = False


@dataclass(frozen=True)
class MailboxGrant:
    refresh_token: str = field(repr=False)
    account_id: str = field(repr=False)
    email: str = field(repr=False)


class ConnectorError(Exception):
    """A safe error code for storage and UI mapping. No provider payload."""

    def __init__(self, code: str, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class RetryableConnectorError(ConnectorError):
    def __init__(self, code: str):
        super().__init__(code, retryable=True)


class ReconnectRequired(ConnectorError):
    def __init__(self):
        super().__init__("INVALID_GRANT")


class HistoryExpired(ConnectorError):
    def __init__(self):
        super().__init__("HISTORY_EXPIRED")


class BaseConnector(ABC):
    @abstractmethod
    def batch(
        self,
        refresh_token: str | None,
        history_id: str | None,
        *,
        source_account: UUID,
        lookback_days: int,
        message_cap: int,
        excerpt_chars: int,
        include_promotions: bool,
        include_social: bool,
    ) -> SyncBatch:
        """Return one bounded batch and a checkpoint safe to commit with it."""


class ConnectorRegistry:
    def __init__(self):
        self._connectors: dict[str, BaseConnector] = {}

    def register(self, source: str, connector: BaseConnector) -> None:
        if source in self._connectors:
            raise ValueError("Connector source is already registered.")
        self._connectors[source] = connector

    def get(self, source: str) -> BaseConnector:
        if source not in self._connectors:
            raise ConnectorError("CONNECTOR_UNAVAILABLE")
        return self._connectors[source]


def content_digest(sender: str, subject: str, body: str, links: tuple[str, ...], names: tuple[str, ...]) -> str:
    """Stable across a duplicate received at a different time or under another ID."""
    encoded = dumps([sender, subject, body, links, names], ensure_ascii=False, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()
