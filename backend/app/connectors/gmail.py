"""Google's OAuth endpoints and the official Gmail v1 read-only REST API."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
import re
from urllib.parse import quote, urlencode
from uuid import UUID

import httpx
from pydantic import EmailStr, TypeAdapter

from app.connectors.base import (
    BaseConnector, ConnectorError, HistoryExpired, MailboxGrant, ReconnectRequired,
    RetryableConnectorError, SyncBatch,
)
from app.connectors.gmail_message import message_fields, normalize


GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
GOOGLE_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE = "https://oauth2.googleapis.com/revoke"
_MESSAGE_FIELDS = message_fields()
_MAX_RESPONSE_BYTES = 8 * 1024 * 1024
_MAX_PAGES = 32
_ID = re.compile(r"[a-zA-Z0-9_-]{1,255}")
_HISTORY_ID = re.compile(r"[0-9]{1,30}")
_EMAIL = TypeAdapter(EmailStr)


def _message_id(value: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Invalid Gmail message ID.")
    return value


def _history_id(value: str) -> str:
    if not isinstance(value, str) or not _HISTORY_ID.fullmatch(value):
        raise ValueError("Invalid Gmail history ID.")
    return value


@dataclass
class _Plan:
    ids: tuple[str, ...]
    checkpoint: str
    truncated: bool


class GmailConnector(BaseConnector):
    def __init__(
        self,
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = "",
        transport: httpx.BaseTransport | None = None,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(
            transport=self.transport, timeout=10, follow_redirects=False, trust_env=False,
        )

    def authorize_url(self, state: str, challenge: str) -> str:
        params = urlencode({
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": GMAIL_SCOPE,
            "access_type": "offline",
            "include_granted_scopes": "false",
            "prompt": "consent select_account",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        return f"{GOOGLE_AUTHORIZE}?{params}"

    def exchange_code(self, code: str, verifier: str) -> MailboxGrant:
        with self._client() as client:
            grant = self._token(client, {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
                "code_verifier": verifier,
            })
            if not isinstance(grant.get("refresh_token"), str) or not grant["refresh_token"]:
                raise ConnectorError("MISSING_REFRESH_TOKEN")
            profile = self._get(client, grant["access_token"], "/profile", {"fields": "emailAddress"})
        # Gmail's profile exposes the mailbox address with gmail.readonly. An OIDC
        # subject would need separate identity consent. Keep this identifier in memory.
        try:
            email = _EMAIL.validate_python(profile["emailAddress"]).lower()
        except (KeyError, ValueError):
            raise ConnectorError("INVALID_MAILBOX_PROFILE") from None
        return MailboxGrant(refresh_token=grant["refresh_token"], account_id=email, email=email)

    def revoke(self, refresh_token: str) -> None:
        with self._client() as client:
            status, data = self._request(client, "POST", GOOGLE_REVOKE, data={"token": refresh_token})
        if status == 400 and data.get("error") == "invalid_token":
            # An already-expired or revoked token cannot grant mailbox access.
            return
        self._verify_status(status, data)

    def _token(self, client: httpx.Client, params: dict[str, str]) -> dict:
        status, grant = self._request(client, "POST", GOOGLE_TOKEN, data={
            "client_id": self.client_id, "client_secret": self.client_secret, **params,
        })
        if grant.get("error") == "invalid_grant":
            raise ReconnectRequired()
        if status == 401 or grant.get("error") in ("invalid_client", "unauthorized_client"):
            raise ConnectorError("GMAIL_CLIENT_REJECTED")
        self._verify_status(status, grant)
        scope = grant.get("scope")
        if params["grant_type"] == "authorization_code" or scope is not None:
            if not isinstance(scope, str) or set(scope.split()) != {GMAIL_SCOPE}:
                raise ConnectorError("GMAIL_PERMISSION_MISMATCH")
        if not isinstance(grant.get("access_token"), str) or not grant["access_token"]:
            raise ConnectorError("GMAIL_RESPONSE_INVALID")
        if not isinstance(grant.get("token_type"), str) or grant["token_type"].lower() != "bearer":
            raise ConnectorError("GMAIL_RESPONSE_INVALID")
        return grant

    @staticmethod
    def _request(client: httpx.Client, method: str, url: str, **options) -> tuple[int, dict]:
        try:
            with client.stream(method, url, **options) as response:
                status = response.status_code
                if status == 429 or status >= 500:
                    GmailConnector._verify_status(status, {})
                buffer = bytearray()
                for chunk in response.iter_bytes():
                    if len(buffer) + len(chunk) > _MAX_RESPONSE_BYTES:
                        raise ConnectorError("GMAIL_RESPONSE_TOO_LARGE")
                    buffer.extend(chunk)
        except httpx.RequestError:
            raise RetryableConnectorError("GMAIL_NETWORK_ERROR") from None
        try:
            data = json.loads(buffer) if buffer else {}
        except (ValueError, UnicodeError):
            if 200 <= status < 300:
                raise ConnectorError("GMAIL_RESPONSE_INVALID") from None
            data = {}
        if not isinstance(data, dict):
            if 200 <= status < 300:
                raise ConnectorError("GMAIL_RESPONSE_INVALID")
            data = {}
        return status, data

    @staticmethod
    def _verify_status(status: int, data: dict) -> None:
        error = data.get("error", {})
        errors = error.get("errors", []) if isinstance(error, dict) else []
        reasons = {
            entry["reason"] for entry in errors
            if isinstance(entry, dict) and isinstance(entry.get("reason"), str)
        } if isinstance(errors, list) else set()
        if status == 429 or (status == 403 and reasons & {"rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded"}):
            raise RetryableConnectorError("GMAIL_RATE_LIMIT")
        if status >= 500:
            raise RetryableConnectorError("GMAIL_UNAVAILABLE")
        if status == 401:
            raise ReconnectRequired()
        if not 200 <= status < 300:
            raise ConnectorError("GMAIL_REQUEST_FAILED")

    def _get(self, client: httpx.Client, access: str, path: str, params: dict) -> dict | None:
        status, data = self._request(
            client, "GET", GMAIL_API + path, params=params, headers={"Authorization": f"Bearer {access}"},
        )
        if status == 404 and path == "/history":
            raise HistoryExpired()
        if status == 404 and path.startswith("/messages/"):
            # Gmail can delete an item between listing its ID and fetching it.
            return None
        self._verify_status(status, data)
        return data

    def _full_plan(self, client: httpx.Client, access: str, days: int, cap: int, excluded: set[str]) -> _Plan:
        # Capture the high-water mark before listing. Mail arriving while we scan
        # will be read by the next history pass and deduplicated in the database.
        profile = self._get(client, access, "/profile", {"fields": "historyId"})
        checkpoint = _history_id(profile["historyId"])
        timestamp = int((datetime.now(UTC) - timedelta(days=days)).timestamp())
        categories = {"CATEGORY_PROMOTIONS": "promotions", "CATEGORY_SOCIAL": "social"}
        query = f"after:{timestamp}" + "".join(
            f" -category:{category}" for label, category in categories.items() if label in excluded
        )
        ids = {}
        page_token = None
        for _ in range(_MAX_PAGES):
            params = {
                "q": query, "includeSpamTrash": "false", "fields": "messages(id),nextPageToken",
                "maxResults": min(cap - len(ids) + 1, 500),
            }
            if page_token:
                params["pageToken"] = page_token
            page = self._get(client, access, "/messages", params)
            for item in page.get("messages", []):
                ids[_message_id(item["id"])] = None
            page_token = page.get("nextPageToken")
            if len(ids) >= cap or not page_token:
                return _Plan(tuple(ids)[:cap], checkpoint, bool(page_token) or len(ids) > cap)
        return _Plan(tuple(ids), checkpoint, True)

    def _incremental_plan(self, client: httpx.Client, access: str, cursor: str, cap: int) -> _Plan:
        # A single history record can contain more messages than the batch cap.
        # A suffix records our relative offset without skipping the unfinished record.
        parts = cursor.split(":")
        start = _history_id(parts[0])
        if len(parts) == 1:
            resume_record, resume_offset = None, 0
        elif len(parts) == 3:
            resume_record, resume_offset = _history_id(parts[1]), int(parts[2])
            if resume_offset < 1:
                raise ValueError("Invalid Gmail history offset.")
        else:
            raise ValueError("Invalid Gmail history cursor.")
        through = start
        page_token = None
        ids = {}
        for _ in range(_MAX_PAGES):
            params = {
                "startHistoryId": start, "historyTypes": "messageAdded", "maxResults": 100,
                "fields": "history(id,messagesAdded(message(id))),nextPageToken,historyId",
            }
            if page_token:
                params["pageToken"] = page_token
            page = self._get(client, access, "/history", params)
            for change in page.get("history", []):
                record_id = _history_id(change["id"])
                if int(record_id) <= int(through):
                    continue
                added = change.get("messagesAdded", [])
                offset = 0
                if resume_record:
                    if int(record_id) < int(resume_record):
                        continue
                    if record_id != resume_record or resume_offset > len(added):
                        raise HistoryExpired()
                    offset = resume_offset
                    resume_record = None
                for index in range(offset, len(added)):
                    message_id = _message_id(added[index]["message"]["id"])
                    if message_id in ids:
                        continue
                    if len(ids) == cap:
                        checkpoint = f"{through}:{record_id}:{index}" if index else through
                        return _Plan(tuple(ids), checkpoint, True)
                    ids[message_id] = None
                through = record_id
            page_token = page.get("nextPageToken")
            if not page_token:
                if resume_record:
                    raise HistoryExpired()
                checkpoint = _history_id(page["historyId"])
                if int(checkpoint) < int(through):
                    raise ValueError("Unexpected Gmail history checkpoint.")
                return _Plan(tuple(ids), checkpoint, False)
        if through == start:
            raise RetryableConnectorError("GMAIL_HISTORY_PAGINATION")
        return _Plan(tuple(ids), through, True)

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
        if not refresh_token:
            raise ReconnectRequired()
        excluded = {"SPAM", "TRASH"}
        if not include_promotions:
            excluded.add("CATEGORY_PROMOTIONS")
        if not include_social:
            excluded.add("CATEGORY_SOCIAL")
        with self._client() as client:
            access = self._token(client, {
                "grant_type": "refresh_token", "refresh_token": refresh_token,
            })["access_token"]
            try:
                mode = "initial" if history_id is None else "incremental"
                if history_id is None:
                    plan = self._full_plan(client, access, lookback_days, message_cap, excluded)
                else:
                    try:
                        plan = self._incremental_plan(client, access, history_id, message_cap)
                    except HistoryExpired:
                        mode = "resync"
                        plan = self._full_plan(client, access, lookback_days, message_cap, excluded)
            except (KeyError, TypeError, ValueError, AttributeError):
                raise ConnectorError("GMAIL_RESPONSE_INVALID") from None

            items = []
            attempted = 0
            failed = 0
            error = None
            retryable = False
            checkpoint_blocked = False
            for message_id in plan.ids:
                attempted += 1
                try:
                    message = self._get(
                        client, access, "/messages/" + quote(message_id, safe=""),
                        {"format": "full", "fields": _MESSAGE_FIELDS},
                    )
                    if message is None or excluded.intersection(message.get("labelIds", [])):
                        continue
                    if message["id"] != message_id:
                        raise ValueError("Unexpected Gmail message ID.")
                    if message.get("threadId") is not None:
                        _message_id(message["threadId"])
                    items.append(normalize(message, source_account, excerpt_chars))
                except ReconnectRequired:
                    raise
                except RetryableConnectorError as exc:
                    failed += 1
                    error = exc.code
                    retryable = True
                    checkpoint_blocked = True
                    break  # Back off instead of adding load to a failing provider.
                except ConnectorError as exc:
                    failed += 1
                    error = exc.code
                    if exc.code not in {"GMAIL_RESPONSE_TOO_LARGE", "GMAIL_RESPONSE_INVALID"}:
                        checkpoint_blocked = True
                except (KeyError, TypeError, ValueError, AttributeError, OSError, OverflowError):
                    failed += 1
                    error = "GMAIL_MESSAGE_INVALID"
            return SyncBatch(
                items=tuple(items), history_id=history_id if checkpoint_blocked else plan.checkpoint, mode=mode,
                truncated=plan.truncated, failed_count=failed, seen_count=attempted,
                error_code=error, retryable=retryable,
            )
