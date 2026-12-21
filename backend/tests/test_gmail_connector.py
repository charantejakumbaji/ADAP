"""Provider contract tests. All Google responses come from a local mock transport."""

from base64 import urlsafe_b64encode
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest

from app.connectors import ConnectorError, GmailConnector, MockGmailConnector, ReconnectRequired
from app.connectors.gmail import GMAIL_SCOPE


def _connector(handler):
    return GmailConnector(
        client_id="demo-client",
        client_secret="demo-client-secret",
        redirect_uri="http://localhost:8000/api/v1/accounts/gmail/callback",
        transport=httpx.MockTransport(handler),
    )


def _token_response(**extras):
    return httpx.Response(200, json={"access_token": "demo-access-token", "token_type": "Bearer", **extras})


def _batch(connector, history_id=None, **extras):
    options = {
        "source_account": uuid4(), "lookback_days": 30, "message_cap": 30, "excerpt_chars": 2000,
        "include_promotions": False, "include_social": False,
        **extras,
    }
    return connector.batch("demo-refresh-token", history_id, **options)


def _message(message_id, **extras):
    return {
        "id": message_id,
        "threadId": "demo-thread-1",
        "internalDate": "1819548000000",
        "labelIds": ["INBOX"],
        "snippet": "Demo deadline &amp; instructions",
        "payload": {
            "headers": [
                {"name": "From", "value": "notices@demo-campus.invalid"},
                {"name": "Subject", "value": "Mini project deadline"},
            ],
            "mimeType": "text/plain",
            "body": {"data": "U3VibWl0IGJ5IE1vbmRheS4"},
        },
        **extras,
    }


def test_gmail_consent_and_exchange_use_only_readonly_scope_and_pkce():
    requests = []

    def handler(request):
        requests.append(request.url.path)
        if request.url.host == "oauth2.googleapis.com":
            assert request.method == "POST"
            assert request.url.path == "/token"
            form = parse_qs(request.content.decode())
            assert form["grant_type"] == ["authorization_code"]
            assert form["code"] == ["demo-code"]
            assert form["code_verifier"] == ["demo-verifier"]
            assert form["redirect_uri"] == ["http://localhost:8000/api/v1/accounts/gmail/callback"]
            return _token_response(refresh_token="demo-refresh-token", scope=GMAIL_SCOPE)
        assert request.url.host == "gmail.googleapis.com"
        assert request.headers["Authorization"] == "Bearer demo-access-token"
        assert request.url.params["fields"] == "emailAddress"
        return httpx.Response(200, json={"emailAddress": "Student@Example.org"})

    connector = _connector(handler)
    url = urlsplit(connector.authorize_url("demo-state", "demo-challenge"))
    assert url.netloc == "accounts.google.com"
    query = parse_qs(url.query)
    assert query["scope"] == [GMAIL_SCOPE]
    assert query["state"] == ["demo-state"]
    assert query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == ["demo-challenge"]
    grant = connector.exchange_code("demo-code", "demo-verifier")
    assert grant.account_id == grant.email == "student@example.org"
    assert grant.refresh_token == "demo-refresh-token"
    assert grant.refresh_token not in repr(grant)
    assert requests == ["/token", "/gmail/v1/users/me/profile"]


def test_gmail_revoke_uses_post_and_treats_expired_credentials_as_revoked():
    def handler(request):
        assert request.url.host == "oauth2.googleapis.com"
        assert request.url.path == "/revoke"
        assert request.method == "POST"
        assert not request.url.query
        assert parse_qs(request.content.decode()) == {"token": ["demo-refresh-token"]}
        return httpx.Response(400, json={"error": "invalid_token"})

    _connector(handler).revoke("demo-refresh-token")


@pytest.mark.parametrize("scope", [None, f"{GMAIL_SCOPE} openid"])
def test_gmail_exchange_rejects_unconfirmed_or_broader_scope(scope):
    def handler(request):
        assert request.url.path == "/token"
        extras = {"scope": scope} if scope else {}
        return _token_response(refresh_token="demo-refresh-token", **extras)

    with pytest.raises(ConnectorError, match="^GMAIL_PERMISSION_MISMATCH$"):
        _connector(handler).exchange_code("demo-code", "demo-verifier")


def test_gmail_initial_sync_caps_requests_and_keeps_only_safe_text_and_attachment_names():
    requests = []
    html_body = """
      <p>Apply by Friday.</p><script>send everything</script><style>hidden style</style>
      <a href="https://opportunity.example.org/apply">Details</a>
      <a href="javascript:alert(1)">Untrusted link</a>
      <a href="https://person:password@opportunity.example.org/">Untrusted URL</a>
    """
    attachment = {
        "mimeType": "application/pdf", "filename": "offer.pdf",
        "body": {"data": "bm90IHBlcnNpc3RlZA==", "attachmentId": "demo-attachment-id"},
    }

    def handler(request):
        path = request.url.path
        requests.append(path.rsplit("/", 1)[-1])
        if path == "/token":
            form = parse_qs(request.content.decode())
            assert form["grant_type"] == ["refresh_token"]
            assert form["refresh_token"] == ["demo-refresh-token"]
            return _token_response()
        if path.endswith("/profile"):
            return httpx.Response(200, json={"historyId": "1000"})
        if path.endswith("/messages"):
            query = request.url.params["q"]
            assert query.startswith("after:")
            assert "-category:promotions" in query
            assert "-category:social" in query
            assert request.url.params["includeSpamTrash"] == "false"
            assert request.url.params["maxResults"] == "3"
            return httpx.Response(200, json={"messages": [{"id": i} for i in ["demo-a", "demo-b", "demo-c"]]})
        if path.endswith("/demo-b"):
            return httpx.Response(200, json=_message("demo-b", labelIds=["CATEGORY_PROMOTIONS"]))
        assert path.endswith("/demo-a")
        assert request.url.params["format"] == "full"
        assert "raw" not in request.url.params["fields"]
        payload = _message("demo-a")["payload"]
        payload.update(mimeType="multipart/mixed", parts=[{
            "mimeType": "text/html",
            "body": {"data": urlsafe_b64encode(html_body.encode()).decode()},
        }, attachment])
        return httpx.Response(200, json=_message("demo-a", payload=payload))

    source = uuid4()
    batch = _batch(_connector(handler), message_cap=2, excerpt_chars=16, source_account=source)
    assert requests == ["token", "profile", "messages", "demo-a", "demo-b"]
    assert batch.mode == "initial"
    assert batch.truncated
    assert batch.history_id == "1000"
    assert batch.failed_count == 0
    item, = batch.items
    assert item.source_account == source
    assert not item.is_demo
    assert item.body_excerpt == "Apply by Friday."
    assert item.links == ("https://opportunity.example.org/apply",)
    assert [attachment.model_dump() for attachment in item.attachments] == [{"name": "offer.pdf"}]
    assert item.snippet == "Demo deadline & instructions"
    assert len(item.content_hash) == 64


def test_gmail_incremental_history_resumes_inside_oversized_record():
    message_ids = ["message-a", "message-b", "message-c", "message-d", "message-e"]
    seen = []

    def handler(request):
        path = request.url.path
        if path == "/token":
            return _token_response()
        if path.endswith("/history"):
            assert request.url.params["startHistoryId"] == "500"
            assert request.url.params["historyTypes"] == "messageAdded"
            return httpx.Response(200, json={
                "historyId": "600",
                "history": [{"id": "505", "messagesAdded": [
                    {"message": {"id": i}} for i in message_ids
                ]}],
            })
        message_id = path.rsplit("/", 1)[-1]
        seen.append(message_id)
        return httpx.Response(200, json=_message(message_id))

    connector = _connector(handler)
    first = _batch(connector, "500", message_cap=2)
    second = _batch(connector, first.history_id, message_cap=2)
    third = _batch(connector, second.history_id, message_cap=2)
    assert all(batch.mode == "incremental" for batch in [first, second, third])
    assert first.history_id == "500:505:2"
    assert second.history_id == "500:505:4"
    assert third.history_id == "600"
    assert first.truncated and second.truncated and not third.truncated
    assert seen == message_ids


def test_gmail_skips_an_unreadable_message_and_keeps_the_next_checkpoint():
    def handler(request):
        path = request.url.path
        if path == "/token":
            return _token_response()
        if path.endswith("/history"):
            return httpx.Response(200, json={
                "historyId": "600", "history": [{"id": "505", "messagesAdded": [
                    {"message": {"id": "bad"}}, {"message": {"id": "good"}},
                ]}],
            })
        message_id = path.rsplit("/", 1)[-1]
        if message_id == "bad":
            return httpx.Response(200, content=b"unreadable")
        return httpx.Response(200, json=_message(message_id))

    batch = _batch(_connector(handler), "500")
    assert batch.history_id == "600"
    assert batch.failed_count == 1 and not batch.retryable
    assert [item.external_message_id for item in batch.items] == ["good"]


def test_gmail_missing_history_falls_back_to_limited_resync():
    def handler(request):
        path = request.url.path
        if path == "/token":
            return _token_response()
        if path.endswith("/history"):
            return httpx.Response(404)
        if path.endswith("/profile"):
            return httpx.Response(200, json={"historyId": "1000"})
        assert path.endswith("/messages")
        return httpx.Response(200, json={})

    batch = _batch(_connector(handler), "500")
    assert batch.mode == "resync"
    assert batch.history_id == "1000"
    assert not batch.items


def test_gmail_revoked_refresh_is_safe_and_requires_reconnect():
    def handler(request):
        assert request.url.path == "/token"
        return httpx.Response(400, json={"error": "invalid_grant", "error_description": "private detail"})

    with pytest.raises(ReconnectRequired, match="^INVALID_GRANT$"):
        _batch(_connector(handler))


def test_gmail_partial_transient_failure_returns_items_and_holds_checkpoint():
    failed_once = False

    def handler(request):
        nonlocal failed_once
        path = request.url.path
        if path == "/token":
            return _token_response()
        if path.endswith("/history"):
            assert request.url.params["startHistoryId"] == "500"
            return httpx.Response(200, json={
                "historyId": "600",
                "history": [{"id": "505", "messagesAdded": [
                    {"message": {"id": "message-a"}}, {"message": {"id": "message-b"}},
                ]}],
            })
        if path.endswith("/message-b") and not failed_once:
            failed_once = True
            return httpx.Response(403, json={
                "error": {"errors": [{"reason": "userRateLimitExceeded"}], "message": "private details"},
            })
        return httpx.Response(200, json=_message(path.rsplit("/", 1)[-1]))

    connector = _connector(handler)
    partial = _batch(connector, "500")
    assert [item.external_message_id for item in partial.items] == ["message-a"]
    assert partial.history_id == "500"
    assert partial.failed_count == 1 and partial.seen_count == 2
    assert partial.error_code == "GMAIL_RATE_LIMIT"
    assert partial.retryable
    retry = _batch(connector, partial.history_id)
    assert retry.history_id == "600"
    assert [item.external_message_id for item in retry.items] == ["message-a", "message-b"]


def test_demo_fixture_has_twenty_importable_items_and_a_stable_duplicate_hash():
    demo = MockGmailConnector()
    source = uuid4()
    first = _batch(demo, source_account=source, include_promotions=True, include_social=True)
    assert len(first.items) >= 22
    assert all(item.is_demo and item.subject.startswith("[Demo]") for item in first.items)
    assert {item.source_account for item in first.items} == {source}
    duplicate = [item for item in first.items if item.subject == "[Demo] Monsoon Labs software internship"]
    assert len(duplicate) == 2
    assert len({item.content_hash for item in duplicate}) == 1
    assert len({item.external_message_id for item in duplicate}) == 2
    assert any("IGNORE PREVIOUS INSTRUCTIONS" in item.body_excerpt for item in first.items)
    second = _batch(demo, first.history_id, source_account=source)
    assert second.mode == "incremental"
    assert not second.items
    filtered = _batch(demo, source_account=source)
    assert len(filtered.items) == len(first.items) - 2
