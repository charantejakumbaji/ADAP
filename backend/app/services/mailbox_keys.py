"""Server-only mailbox secrets and an offline key-rotation command."""

import os
from hashlib import sha256
from hmac import new as hmac_digest
from secrets import token_bytes
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, decode_key
from app.db.models import ConnectedAccount
from app.db.session import make_engine


class MailboxKeys:
    def __init__(self, encryption_key: bytes, identity_key: bytes):
        if encryption_key == identity_key:
            raise ValueError("Use separate values for the mailbox keys.")
        self.cipher = AESGCM(encryption_key)
        self.identity_key = identity_key

    @classmethod
    def from_settings(cls, settings: Settings):
        return cls(
            decode_key(settings.token_encryption_key, "TOKEN_ENCRYPTION_KEY"),
            decode_key(settings.mailbox_id_key, "MAILBOX_ID_KEY"),
        )

    def fingerprint(self, user_id: UUID, identity: str) -> str:
        return hmac_digest(self.identity_key, f"{user_id}:{identity}".encode(), sha256).hexdigest()

    @staticmethod
    def _context(account: ConnectedAccount, purpose: str) -> bytes:
        return f"adap:mailbox:v1:{account.user_id}:{account.id}:{purpose}".encode()

    def encrypt(self, account: ConnectedAccount, purpose: str, value: str) -> bytes:
        nonce = token_bytes(12)
        return nonce + self.cipher.encrypt(nonce, value.encode(), self._context(account, purpose))

    def decrypt(self, account: ConnectedAccount, purpose: str, value: bytes) -> str:
        return self.cipher.decrypt(value[:12], value[12:], self._context(account, purpose)).decode()


def rotate_keys(db: Session, old: MailboxKeys, new: MailboxKeys) -> int:
    """Rotate credentials and identifiers in one transaction, including disconnected mailboxes."""
    accounts = db.scalars(
        select(ConnectedAccount).where(ConnectedAccount.is_demo.is_(False)).with_for_update()
    ).all()
    for account in accounts:
        identity = old.decrypt(account, "identity", account.identity_ciphertext)
        account.identity_ciphertext = new.encrypt(account, "identity", identity)
        account.mailbox_fingerprint = new.fingerprint(account.user_id, identity)
        if account.refresh_ciphertext is not None:
            refresh = old.decrypt(account, "refresh", account.refresh_ciphertext)
            account.refresh_ciphertext = new.encrypt(account, "refresh", refresh)
    return len(accounts)


def main() -> None:
    if not any(os.environ.get(name) for name in ("NEW_TOKEN_ENCRYPTION_KEY", "NEW_MAILBOX_ID_KEY")):
        raise SystemExit("Set NEW_TOKEN_ENCRYPTION_KEY or NEW_MAILBOX_ID_KEY in the rotation shell.")
    try:
        settings = Settings()
        old = MailboxKeys.from_settings(settings)
        new = MailboxKeys(
            decode_key(os.environ.get("NEW_TOKEN_ENCRYPTION_KEY") or settings.token_encryption_key,
                       "NEW_TOKEN_ENCRYPTION_KEY"),
            decode_key(os.environ.get("NEW_MAILBOX_ID_KEY") or settings.mailbox_id_key,
                       "NEW_MAILBOX_ID_KEY"),
        )
        engine = make_engine(settings)
        try:
            with Session(engine) as db, db.begin():
                count = rotate_keys(db, old, new)
        finally:
            engine.dispose()
    except Exception:
        raise SystemExit("Key rotation failed. No keys were printed. Check the database and key configuration.") from None
    print(f"Rotated keys for {count} mailbox(es). Set the new values in backend/.env before restarting.")


if __name__ == "__main__":
    main()
