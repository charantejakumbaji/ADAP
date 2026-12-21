"""Connector interfaces and factories used by the application sync service."""

from app.connectors.base import (
    AttachmentMetadata, BaseConnector, CommunicationItem, ConnectorError, ConnectorRegistry,
    HistoryExpired, MailboxGrant, ReconnectRequired, RetryableConnectorError, SyncBatch,
)
from app.connectors.gmail import GmailConnector
from app.connectors.mock import MockGmailConnector

__all__ = [
    "AttachmentMetadata",
    "BaseConnector",
    "CommunicationItem",
    "ConnectorError",
    "ConnectorRegistry",
    "GmailConnector",
    "HistoryExpired",
    "MailboxGrant",
    "MockGmailConnector",
    "ReconnectRequired",
    "RetryableConnectorError",
    "SyncBatch",
]
