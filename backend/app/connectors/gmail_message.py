"""Convert Gmail MIME fields to bounded plain text. Message content is untrusted."""

from base64 import urlsafe_b64decode
from binascii import Error as Base64Error
from datetime import UTC, datetime
from email.message import Message
from html import unescape
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from uuid import UUID

from app.connectors.base import AttachmentMetadata, CommunicationItem, content_digest


_BLOCKS = frozenset({"p", "br", "li", "div", "section", "tr", "h1", "h2", "h3", "blockquote"})
_HIDDEN = frozenset({"script", "style", "head", "svg", "iframe", "template", "object", "noscript"})
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")
_HTTP_LINK = re.compile(r"""https?://[^\s<>"']+""", re.IGNORECASE)
_TEXT_LIMIT = 64 * 1024
_MAX_PART_DEPTH = 6


class _PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.segments = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in _HIDDEN:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag in _BLOCKS:
            self.segments.append("\n")
        if tag == "a":
            self.links.extend(value for key, value in attrs if key == "href" and value)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        if not self.hidden and tag in _BLOCKS:
            self.segments.append("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if not self.hidden:
            self.segments.append(data)


def _headers(part: dict) -> dict[str, str]:
    return {field["name"].lower(): field["value"] for field in part.get("headers", [])}


def _plain_text(value: str, *, multiline: bool = False) -> str:
    text = _CONTROL_CHARS.sub("", value)
    if not multiline:
        return " ".join(text.split())
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def _decode(part: dict, headers: dict[str, str]) -> str:
    data = part.get("body", {}).get("data", "")
    # A prefix cut at a multiple of four still decodes cleanly.
    data = data[:4 * _TEXT_LIMIT]
    try:
        raw = urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (Base64Error, ValueError):
        return ""
    message = Message()
    message["Content-Type"] = headers.get("content-type", "text/plain")
    charset = message.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, errors="replace")[:_TEXT_LIMIT]
    except (LookupError, ValueError):
        return raw.decode("utf-8", errors="replace")[:_TEXT_LIMIT]


def _read_parts(
    part: dict, text: list[str], html: list[str], names: list[str], depth: int = 0,
) -> None:
    if depth > _MAX_PART_DEPTH:
        return
    headers = _headers(part)
    filename = _plain_text(part.get("filename", ""))[:255]
    if filename and len(names) < 20:
        names.append(filename)
    mime_type = part.get("mimeType", "").lower()
    if filename or headers.get("content-disposition", "").lower().startswith("attachment"):
        return
    if mime_type == "text/plain":
        text.append(_decode(part, headers))
    elif mime_type == "text/html":
        html.append(_decode(part, headers))
    elif mime_type.startswith("multipart/"):
        for child in part.get("parts", []):
            _read_parts(child, text, html, names, depth + 1)


def _take_links(candidates: list[str]) -> tuple[str, ...]:
    result = []
    for candidate in candidates:
        url = unescape(candidate).strip().rstrip(").,;]")
        if len(url) > 1000 or any(char.isspace() for char in url):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None:
                continue
        except ValueError:
            continue
        if url not in result:
            result.append(url)
        if len(result) == 12:
            break
    return tuple(result)


def message_fields(depth: int = _MAX_PART_DEPTH) -> str:
    """Gmail allows explicit nested field selections but no recursive wildcard."""
    payload = "mimeType,filename,headers(name,value),body(data)"
    selection = payload
    for _ in range(depth):
        selection = f"{payload},parts({selection})"
    return f"id,threadId,labelIds,internalDate,snippet,payload({selection})"


def normalize(message: dict, source_account: UUID, excerpt_chars: int) -> CommunicationItem:
    payload = message.get("payload", {})
    headers = _headers(payload)
    sender = _plain_text(headers.get("from", ""))[:320]
    subject = _plain_text(headers.get("subject", ""))[:500]
    snippet = _plain_text(unescape(message.get("snippet", "")))[:500]

    text_parts, html_parts, names = [], [], []
    _read_parts(payload, text_parts, html_parts, names)
    parser = _PlainHTML()
    parser.feed("\n".join(html_parts)[:_TEXT_LIMIT])
    parser.close()
    plain = _plain_text("\n".join(text_parts)[:_TEXT_LIMIT], multiline=True)
    html = _plain_text("".join(parser.segments), multiline=True)
    cleaned = plain or html or snippet
    links = _take_links(_HTTP_LINK.findall(cleaned) + parser.links)
    attachments = tuple(dict.fromkeys(names))
    received_at = datetime.fromtimestamp(int(message["internalDate"]) / 1000, tz=UTC)

    return CommunicationItem(
        source_type="gmail",
        source_account=source_account,
        external_message_id=message["id"],
        thread_id=message.get("threadId"),
        sender=sender,
        subject=subject,
        received_at=received_at,
        snippet=snippet,
        body_excerpt=cleaned[:excerpt_chars],
        links=links,
        attachments=tuple(AttachmentMetadata(name=name) for name in attachments),
        content_hash=content_digest(sender, subject, cleaned, links, attachments),
        is_demo=False,
    )
