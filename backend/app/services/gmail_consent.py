"""Short-lived Gmail consent state bound to the browser and the ADAP session."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from uuid import UUID

COOKIE_NAME = "adap_gmail_flow"
COOKIE_PATH = "/api/v1/accounts/gmail"
FLOW_SECONDS = 600


@dataclass(frozen=True)
class PendingConsent:
    user_id: UUID
    authenticated_at: datetime
    account_id: UUID | None
    generation: int | None
    expires_at: float
    state: str = field(repr=False)
    verifier: str = field(repr=False)

    @property
    def challenge(self) -> str:
        return urlsafe_b64encode(sha256(self.verifier.encode()).digest()).decode().rstrip("=")


class GmailConsent:
    def __init__(self):
        self._pending: dict[str, PendingConsent] = {}
        self._lock = Lock()

    def start(self, *, user_id, authenticated_at, account_id, generation, previous):
        handle = token_urlsafe(32)
        now = monotonic()
        flow = PendingConsent(
            user_id, authenticated_at, account_id, generation, now + FLOW_SECONDS,
            token_urlsafe(32), token_urlsafe(48),
        )
        with self._lock:
            self._pending = {key: item for key, item in self._pending.items() if item.expires_at > now}
            self._pending.pop(previous, None)
            self._pending[handle] = flow
        return handle, flow

    def consume(self, handle: str | None, state: str) -> PendingConsent | None:
        with self._lock:
            flow = self._pending.pop(handle, None)
        if flow and flow.expires_at > monotonic() and compare_digest(flow.state.encode(), state.encode()):
            return flow
        return None
