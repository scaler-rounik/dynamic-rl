"""Message bodies and request payloads as the compose window builds them.

From ``frontend/app/components/NewMailComposer/NewMailComposer.tsx`` and
``frontend/app/mail/[accountId]/MailContext.tsx``:

* typed text becomes one ``<p>`` per line (``plainTextToHtml``: an empty line is ``<p></p>``);
* a new message starts with the default signature for new messages, a reply or forward with the
  default signature for replies / forwards: ``<p><br></p>`` followed by the signature's HTML,
  after the text the user types;
* a reply or forward quotes the original under a rule: From, Sent, To and Subject lines and
  then the original body (``generateReplyQuoteHtml`` / ``generateForwardQuoteHtml``);
* Reply addresses the sender; Reply all the sender and the original To line (To) and its Cc
  line (Cc), without the mailbox owner; the subject gets ``Re: `` (forward: ``Fw: ``) unless it
  already starts with it; a forward carries the original's attachments;
* the request is ``POST /api/messages`` with ``to`` / ``cc`` / ``bcc`` recipient objects,
  ``subject`` (``(No subject)`` when empty), ``body_html``, ``body_text``, ``importance``,
  ``thread_id`` and ``in_reply_to_id`` of the original, ``message_type`` and base64
  ``attachments``; a draft is ``POST /api/messages/drafts`` (no thread link; the subject is
  stored as typed) and ``PUT /api/messages/drafts/{id}`` replaces it whole.
"""

from __future__ import annotations

import base64
import binascii
import html
import re
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from outlook_mcp import client, clock, constants, mailbox
from outlook_mcp.htmltext import html_to_text

_NAMED_RE = re.compile(r"^\s*\"?([^\"<]*?)\"?\s*<\s*([^<>\s]+)\s*>\s*$")
_SEPARATOR = '<p><br></p><hr style="border: none; border-top: 1px solid #d1d1d1; margin: 16px 0;"><p></p>'


class NewAttachment(BaseModel):
    """A file to attach, given as its bytes (what picking a file from disk does)."""

    filename: str = Field(description="File name shown on the attachment, e.g. 'engagement-letter.pdf'.")
    content_base64: str = Field(description="The file's bytes, base64-encoded.")
    mime_type: str | None = Field(default=None, description="e.g. application/pdf; guessed from the name when left out.")


_MIME_BY_EXT = {
    "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
    "webp": "image/webp", "bmp": "image/bmp", "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain", "csv": "text/csv",
}


def parse_recipients(values: list[str] | None, argument: str) -> list[dict[str, Any]]:
    """Recipient objects for ``to`` / ``cc`` / ``bcc``: ``email`` or ``Name <email>`` entries.

    The composer accepts an address only when it looks like ``x@y.z`` and drops a repeat within
    the same line; a typed address has no name, a picked suggestion carries one.
    """
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in values or []:
        text = str(raw or "").strip()
        if not text:
            continue
        name: str | None = None
        match = _NAMED_RE.match(text)
        if match:
            name, email = (match.group(1).strip() or None), match.group(2).strip()
        else:
            email = text
        if not constants.COMPOSE_EMAIL_RE.match(email):
            raise ToolError(f"Argument '{argument}': '{text}' is not an email address (expected name@domain.tld).")
        if email.lower() in seen:
            continue
        seen.add(email.lower())
        out.append({"email": email, "name": name, "type": argument})
    return out


def text_to_html(text: str) -> str:
    """``plainTextToHtml`` of the app: one paragraph per line, an empty line as ``<p></p>``."""
    lines = re.split(r"\r\n|\r|\n", text)
    return "".join(f"<p>{html.escape(line, quote=False)}</p>" if line else "<p></p>" for line in lines)


def typed_html(body: str | None, body_is_html: bool) -> str:
    if not body:
        return ""
    return body if body_is_html else text_to_html(body)


def default_signature(kind: str) -> dict[str, Any] | None:
    """The signature the composer drops in: the default for new messages or for replies / forwards."""
    flag = "is_default_new" if kind == "new" else "is_default_reply"
    return next((s for s in mailbox.signatures() if s.get(flag)), None)


def signature_block(kind: str, include: bool) -> tuple[str, str | None]:
    """``(html, signature name)``: ``<p><br></p>`` + the default signature's HTML, or nothing."""
    if not include:
        return "", None
    sig = default_signature(kind)
    if sig is None:
        return "", None
    return f"<p><br></p>{sig.get('content_html') or ''}", str(sig.get("name"))


def quote_html(original: dict[str, Any]) -> str:
    """The quoted original under a reply or forward (the two quotes are built the same way)."""
    sender = original.get("sender") or {}
    to_line = ", ".join(r["email"] for r in original.get("recipients") or [] if r.get("type") == "to")
    original_html = original.get("body_html") or f"<p>{original.get('body_text') or ''}</p>"
    return (
        f"<p><br></p>{_SEPARATOR}"
        f"<p><strong>From:</strong> {sender.get('name') or ''} &lt;{sender.get('email') or ''}&gt;</p>"
        f"<p><strong>Sent:</strong> {clock.quote_date(original.get('sent_at'))}</p>"
        f"<p><strong>To:</strong> {to_line}</p>"
        f"<p><strong>Subject:</strong> {original.get('subject') or '(No subject)'}</p>"
        f"<p><br></p>{original_html}"
    )


def assemble(typed: str, signature: str, quote: str) -> str:
    """The editor's content: the typed text where the cursor starts, then signature, then quote.

    A composer that opens with a signature or a quote starts with an empty paragraph the typed
    text replaces; one that opens empty holds only what was typed.
    """
    if signature or quote:
        return (typed or "<p><br></p>") + signature + quote
    return typed or "<p></p>"


def body_text_of(body_html: str) -> str:
    """The editor's plain text (``getText()``) of a body: blocks separated by blank lines."""
    return html_to_text(body_html)


def reply_subject(subject: str) -> str:
    return subject if subject.startswith(("Re:", "RE:")) else f"Re: {subject}"


def forward_subject(subject: str) -> str:
    return subject if subject.startswith(("Fw:", "FW:")) else f"Fw: {subject}"


def reply_recipients(original: dict[str, Any], reply_all: bool, owner_email: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(to, cc)`` of the reply composer (``replyTo`` / ``replyToEmails`` / ``replyCcEmails``)."""
    sender_email = (original.get("sender") or {}).get("email") or ""
    if not reply_all:
        return [{"email": sender_email, "name": None, "type": "to"}], []
    to_emails = [sender_email]
    for r in original.get("recipients") or []:
        if r.get("type") == "to" and r.get("email") not in to_emails:
            to_emails.append(r["email"])
    me = owner_email.lower()
    to = [{"email": e, "name": None, "type": "to"} for e in to_emails if e and e.lower() != me]
    cc = [{"email": r["email"], "name": None, "type": "cc"}
          for r in original.get("recipients") or [] if r.get("type") == "cc" and r.get("email", "").lower() != me]
    return to, cc


def attachment_payload(filename: str, content: bytes, mime_type: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "content_type": mime_type or "application/octet-stream",
        "size_bytes": len(content),
        "file_data": base64.b64encode(content).decode("ascii"),
        "is_inline": False,
    }


def new_attachments(files: list[NewAttachment] | None) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for index, item in enumerate(files or []):
        name = (item.filename or "").strip()
        if not name:
            raise ToolError(f"attachments[{index}]: 'filename' is empty.")
        try:
            content = base64.b64decode(item.content_base64 or "", validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ToolError(f"attachments[{index}] ('{name}'): content_base64 is not valid base64.") from exc
        if not content:
            raise ToolError(f"attachments[{index}] ('{name}'): the file is empty.")
        if len(content) > constants.ATTACHMENT_MAX_BYTES:
            raise ToolError(f"attachments[{index}] ('{name}'): larger than the 10 MB an attachment may have.")
        mime = (item.mime_type or "").strip() or _MIME_BY_EXT.get(name.rsplit(".", 1)[-1].lower(), "application/octet-stream")
        payloads.append(attachment_payload(name, content, mime))
    return payloads


def existing_attachments(attachments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Re-send attachments that already exist, as the composer does: download each file and
    include its bytes (forwarding, re-saving or sending a draft)."""
    payloads: list[dict[str, Any]] = []
    for a in attachments:
        content, mime, _ = client.download(
            f"/api/attachments/{int(a['id'])}/download",
            not_found=f"Attachment {a['id']} no longer exists.",
        )
        payloads.append(attachment_payload(a["filename"], content, a.get("content_type") or mime))
    return payloads


def attachments_by_id(ids: list[int] | None) -> list[dict[str, Any]]:
    """Attach files that are already in the mailbox (attachment ids from get_message)."""
    payloads: list[dict[str, Any]] = []
    for attachment_id in ids or []:
        content, mime, filename = client.download(
            f"/api/attachments/{int(attachment_id)}/download",
            not_found=f"No attachment with id {attachment_id}; attachment ids come from get_message.",
        )
        payloads.append(attachment_payload(filename or f"attachment-{attachment_id}", content,
                                           (mime or "").split(";")[0].strip()))
    return payloads
