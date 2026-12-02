"""Compose tools: send, reply, forward, and drafts (save, update, send, delete)."""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, compose, mailbox
from outlook_mcp.compose import NewAttachment
from outlook_mcp.mailbox import Folders
from outlook_mcp.tools._common import additive, mutating

Importance = Literal["low", "normal", "high"]


def _sent_summary(message: dict[str, Any], folders: Folders | None = None) -> dict[str, Any]:
    rec: dict[str, list[str]] = {"to": [], "cc": [], "bcc": []}
    for r in message.get("recipients") or []:
        rec.setdefault(r.get("type") or "to", []).append(r.get("email"))
    out = {
        "message_id": message.get("id"),
        "thread_id": message.get("thread_id"),
        "subject": message.get("subject"),
        "to": rec["to"], "cc": rec["cc"], "bcc": rec["bcc"],
        "importance": message.get("importance"),
        "sent_at": message.get("sent_at"),
        "message_type": message.get("message_type"),
        "attachments": [a.get("filename") for a in message.get("attachments") or []],
    }
    if folders is not None:
        out["folder"] = folders.ref(message.get("folder_id"))
    return out


def _require_to(to: list[dict[str, Any]]) -> None:
    if not to:
        raise ToolError("Please add at least one recipient: the message needs an address on the To line.")


def _draft(draft_id: int) -> dict[str, Any]:
    message = mailbox.load_message(draft_id)
    if not message.get("is_draft") or message.get("folder_slug") != "drafts":
        raise ToolError(
            f"Message {draft_id} is not a draft in Drafts (it is in '{message.get('folder_slug')}'). "
            "Drafts are listed by list_messages(folder='drafts')."
        )
    return message


def _draft_view(saved: dict[str, Any], signature: str | None = None) -> dict[str, Any]:
    out = {
        "draft_id": saved.get("id"),
        "subject": saved.get("subject"),
        "to": [r.get("email") for r in saved.get("to") or []],
        "cc": [r.get("email") for r in saved.get("cc") or []],
        "bcc": [r.get("email") for r in saved.get("bcc") or []],
        "importance": saved.get("importance"),
        "attachments": [a.get("filename") for a in saved.get("attachments") or []],
        "folder": "Drafts",
        "updated_at": saved.get("updated_at"),
    }
    if signature:
        out["signature_inserted"] = signature
    return out


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=additive("Send Email"))
    def send_email(
        to: list[str],
        subject: str = "",
        body: str = "",
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        body_is_html: bool = False,
        importance: Importance = "normal",
        include_signature: bool = True,
        attachments: list[NewAttachment] | None = None,
        attach_existing: list[int] | None = None,
    ) -> dict[str, Any]:
        """Compose and send a new message (New mail > Send). It is saved in Sent Items.

        Args:
            to: recipients, each 'name@domain.tld' or 'Name <name@domain.tld>' (at least one).
            subject: the subject ('(No subject)' when empty).
            body: the text; each line becomes a paragraph. With body_is_html=true it is used as HTML.
            cc, bcc: more recipients.
            importance: low, normal or high (the High / Low importance buttons).
            include_signature: put the default signature for new messages under the text, as the
                compose window does (nothing is added when no default is set).
            attachments: files to attach, each {filename, content_base64, mime_type?}.
            attach_existing: ids of files already in the mailbox (from get_message) to attach again.

        The sender is always the mailbox owner and the send time is the workspace's clock.
        """
        to_list = compose.parse_recipients(to, "to")
        _require_to(to_list)
        cc_list = compose.parse_recipients(cc, "cc")
        bcc_list = compose.parse_recipients(bcc, "bcc")
        files = compose.new_attachments(attachments) + compose.attachments_by_id(attach_existing)
        signature, sig_name = compose.signature_block("new", include_signature)
        body_html = compose.assemble(compose.typed_html(body, body_is_html), signature, "")
        payload: dict[str, Any] = {
            "to": to_list, "cc": cc_list, "bcc": bcc_list,
            "subject": subject or "(No subject)",
            "body_html": body_html,
            "body_text": compose.body_text_of(body_html),
            "importance": importance,
            "thread_id": None,
            "in_reply_to_id": None,
            "message_type": "new",
        }
        if files:
            payload["attachments"] = files
        sent = client.post("/api/messages", payload)
        result = {"sent": True, **_sent_summary(sent, Folders())}
        if sig_name:
            result["signature_inserted"] = sig_name
        return result

    @mcp.tool(annotations=additive("Reply To Message"))
    def reply_to_message(
        message_id: int,
        body: str,
        reply_all: bool = False,
        add_to: list[str] | None = None,
        add_cc: list[str] | None = None,
        bcc: list[str] | None = None,
        body_is_html: bool = False,
        importance: Importance = "normal",
        include_signature: bool = True,
        attachments: list[NewAttachment] | None = None,
        attach_existing: list[int] | None = None,
    ) -> dict[str, Any]:
        """Reply (or Reply all) to a message and send it, in the same conversation.

        As the reply composer does: Reply addresses the sender; Reply all also the original To line
        and its Cc line (never the mailbox owner). The subject becomes 'Re: <subject>', your text
        goes on top, then the default signature for replies, then the quoted original (From, Sent,
        To, Subject and its body).

        Args:
            message_id: the message replied to.
            body: your reply; each line becomes a paragraph (body_is_html=true: used as HTML).
            reply_all: Reply all instead of Reply.
            add_to / add_cc / bcc: more recipients typed into the composer.
            importance, include_signature, attachments, attach_existing: as in send_email.
        """
        original = mailbox.load_message(message_id)
        if original.get("is_draft"):
            raise ToolError(f"Message {message_id} is a draft; open it with update_draft / send_draft instead.")
        owner = mailbox.me()
        to_list, cc_list = compose.reply_recipients(original, reply_all, str(owner.get("email") or ""))
        seen = {r["email"].lower() for r in to_list}
        for r in compose.parse_recipients(add_to, "to"):
            if r["email"].lower() not in seen:
                to_list.append(r)
                seen.add(r["email"].lower())
        seen_cc = {r["email"].lower() for r in cc_list}
        for r in compose.parse_recipients(add_cc, "cc"):
            if r["email"].lower() not in seen_cc:
                cc_list.append(r)
                seen_cc.add(r["email"].lower())
        _require_to(to_list)
        files = compose.new_attachments(attachments) + compose.attachments_by_id(attach_existing)
        signature, sig_name = compose.signature_block("reply", include_signature)
        body_html = compose.assemble(compose.typed_html(body, body_is_html), signature, compose.quote_html(original))
        payload: dict[str, Any] = {
            "to": to_list, "cc": cc_list, "bcc": compose.parse_recipients(bcc, "bcc"),
            "subject": compose.reply_subject(original.get("subject") or "(No subject)"),
            "body_html": body_html,
            "body_text": compose.body_text_of(body_html),
            "importance": importance,
            "thread_id": original.get("thread_id"),
            "in_reply_to_id": original.get("id"),
            "message_type": "reply",
        }
        if files:
            payload["attachments"] = files
        sent = client.post("/api/messages", payload)
        result = {"sent": True, "in_reply_to": message_id, **_sent_summary(sent, Folders())}
        if sig_name:
            result["signature_inserted"] = sig_name
        return result

    @mcp.tool(annotations=additive("Forward Message"))
    def forward_message(
        message_id: int,
        to: list[str],
        body: str = "",
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        body_is_html: bool = False,
        importance: Importance = "normal",
        include_signature: bool = True,
        keep_attachments: bool = True,
        attachments: list[NewAttachment] | None = None,
    ) -> dict[str, Any]:
        """Forward a message to other people and send it, in the same conversation.

        As the forward composer does: the subject becomes 'Fw: <subject>', your text goes on top,
        then the default signature for replies / forwards, then the original (From, Sent, To,
        Subject and its body), and the original's attached files come along.

        Args:
            message_id: the message forwarded.
            to: recipients (at least one); cc, bcc: more.
            body: your note above the forwarded message.
            keep_attachments: keep the original's files on the forward (remove them with false).
            attachments: more files to attach, each {filename, content_base64, mime_type?}.
            importance, include_signature, body_is_html: as in send_email.
        """
        original = mailbox.load_message(message_id)
        if original.get("is_draft"):
            raise ToolError(f"Message {message_id} is a draft; send it with send_draft instead.")
        to_list = compose.parse_recipients(to, "to")
        _require_to(to_list)
        files = (compose.existing_attachments(original.get("attachments") or []) if keep_attachments else [])
        files += compose.new_attachments(attachments)
        signature, sig_name = compose.signature_block("reply", include_signature)
        body_html = compose.assemble(compose.typed_html(body, body_is_html), signature, compose.quote_html(original))
        payload: dict[str, Any] = {
            "to": to_list,
            "cc": compose.parse_recipients(cc, "cc"),
            "bcc": compose.parse_recipients(bcc, "bcc"),
            "subject": compose.forward_subject(original.get("subject") or "(No subject)"),
            "body_html": body_html,
            "body_text": compose.body_text_of(body_html),
            "importance": importance,
            "thread_id": original.get("thread_id"),
            "in_reply_to_id": original.get("id"),
            "message_type": "forward",
        }
        if files:
            payload["attachments"] = files
        sent = client.post("/api/messages", payload)
        result = {"sent": True, "forwarded": message_id, **_sent_summary(sent, Folders())}
        if sig_name:
            result["signature_inserted"] = sig_name
        return result

    @mcp.tool(annotations=additive("Save Draft"))
    def save_draft(
        to: list[str] | None = None,
        subject: str = "",
        body: str = "",
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        body_is_html: bool = False,
        importance: Importance = "normal",
        include_signature: bool = True,
        attachments: list[NewAttachment] | None = None,
        attach_existing: list[int] | None = None,
        reply_to_message_id: int | None = None,
        reply_all: bool = False,
    ) -> dict[str, Any]:
        """Save a message as a draft in Drafts without sending it (closing the compose tab saves it).

        With reply_to_message_id the draft is the reply composer's content (its Reply / Reply all
        recipients, 'Re: ' subject, signature and quoted original) plus anything given here; the
        app stores a draft on its own, outside the original's conversation.

        Args:
            to, cc, bcc: recipients ('name@domain.tld' or 'Name <...>'); a draft may have none.
            subject: stored as typed (may be empty).
            body: the text; each line a paragraph (body_is_html=true: used as HTML).
            importance, include_signature, attachments, attach_existing: as in send_email.
            reply_to_message_id / reply_all: start from a reply to that message.

        Returns draft_id, for update_draft, send_draft and delete_draft.
        """
        to_list = compose.parse_recipients(to, "to")
        cc_list = compose.parse_recipients(cc, "cc")
        quote = ""
        kind = "new"
        if reply_to_message_id is not None:
            original = mailbox.load_message(reply_to_message_id)
            owner = mailbox.me()
            pre_to, pre_cc = compose.reply_recipients(original, reply_all, str(owner.get("email") or ""))
            known = {r["email"].lower() for r in pre_to}
            to_list = pre_to + [r for r in to_list if r["email"].lower() not in known]
            known_cc = {r["email"].lower() for r in pre_cc}
            cc_list = pre_cc + [r for r in cc_list if r["email"].lower() not in known_cc]
            subject = subject or compose.reply_subject(original.get("subject") or "(No subject)")
            quote = compose.quote_html(original)
            kind = "reply"
        files = compose.new_attachments(attachments) + compose.attachments_by_id(attach_existing)
        signature, sig_name = compose.signature_block(kind, include_signature)
        body_html = compose.assemble(compose.typed_html(body, body_is_html), signature, quote)
        if not (subject.strip() or body_html.strip() not in ("<p></p>", "") or to_list or files):
            raise ToolError("Nothing to save: an empty draft (no recipient, subject, text or file) is not kept by the app.")
        payload: dict[str, Any] = {
            "to": to_list, "cc": cc_list, "bcc": compose.parse_recipients(bcc, "bcc"),
            "subject": subject,
            "body_html": body_html,
            "body_text": compose.body_text_of(body_html),
            "importance": importance,
        }
        if files:
            payload["attachments"] = files
        saved = client.post("/api/messages/drafts", payload)
        return {"saved": True, **_draft_view(saved, sig_name)}

    @mcp.tool(annotations=mutating("Update Draft"))
    def update_draft(
        draft_id: int,
        to: list[str] | None = None,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
        subject: str | None = None,
        body: str | None = None,
        body_is_html: bool = False,
        importance: Importance | None = None,
        add_attachments: list[NewAttachment] | None = None,
        remove_attachment_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Change a draft: open it in the compose tab, edit, and let it save.

        Only what you give changes. to / cc / bcc replace that line's recipients (an empty list
        clears it); body replaces the whole body (signature and quote included); files already on
        the draft stay unless listed in remove_attachment_ids.
        """
        draft = _draft(draft_id)
        lines: dict[str, list[dict[str, Any]]] = {"to": [], "cc": [], "bcc": []}
        for r in draft.get("recipients") or []:
            lines.setdefault(r.get("type") or "to", []).append({"email": r["email"], "name": r.get("name"), "type": r.get("type")})
        for kind, given in (("to", to), ("cc", cc), ("bcc", bcc)):
            if given is not None:
                lines[kind] = compose.parse_recipients(given, kind)
        keep = [a for a in draft.get("attachments") or [] if int(a["id"]) not in set(remove_attachment_ids or [])]
        unknown = set(remove_attachment_ids or []) - {int(a["id"]) for a in draft.get("attachments") or []}
        if unknown:
            raise ToolError(f"remove_attachment_ids {sorted(unknown)} are not attachments of draft {draft_id}.")
        files = compose.existing_attachments(keep) + compose.new_attachments(add_attachments)
        body_html = compose.typed_html(body, body_is_html) if body is not None else (draft.get("body_html") or "")
        payload: dict[str, Any] = {
            "to": lines["to"], "cc": lines["cc"], "bcc": lines["bcc"],
            "subject": draft.get("subject") if subject is None else subject,
            "body_html": body_html,
            "body_text": compose.body_text_of(body_html) if body is not None else draft.get("body_text"),
            "importance": importance or draft.get("importance") or "normal",
        }
        if files:
            payload["attachments"] = files
        saved = client.put(f"/api/messages/drafts/{draft_id}", payload, not_found=f"Draft {draft_id} not found.")
        return {"updated": True, **_draft_view(saved)}

    @mcp.tool(annotations=additive("Send Draft"))
    def send_draft(draft_id: int) -> dict[str, Any]:
        """Send a draft as it is (open it from Drafts, then Send): the message goes to Sent Items
        and the draft is removed from Drafts. The draft needs at least one To recipient."""
        draft = _draft(draft_id)
        to_list = [{"email": r["email"], "name": r.get("name"), "type": "to"}
                   for r in draft.get("recipients") or [] if r.get("type") == "to"]
        _require_to(to_list)
        files = compose.existing_attachments(draft.get("attachments") or [])
        payload: dict[str, Any] = {
            "to": to_list,
            "cc": [{"email": r["email"], "name": r.get("name"), "type": "cc"} for r in draft.get("recipients") or [] if r.get("type") == "cc"],
            "bcc": [{"email": r["email"], "name": r.get("name"), "type": "bcc"} for r in draft.get("recipients") or [] if r.get("type") == "bcc"],
            "subject": draft.get("subject") or "(No subject)",
            "body_html": draft.get("body_html") or "<p></p>",
            "body_text": draft.get("body_text") or "",
            "importance": draft.get("importance") or "normal",
            "thread_id": None,
            "in_reply_to_id": None,
            "message_type": "new",
        }
        if files:
            payload["attachments"] = files
        sent = client.post("/api/messages", payload)
        client.delete(f"/api/messages/drafts/{draft_id}", not_found=f"Draft {draft_id} was already gone.")
        return {"sent": True, "draft_removed": draft_id, **_sent_summary(sent, Folders())}

    @mcp.tool(annotations=mutating("Delete Draft"))
    def delete_draft(draft_id: int) -> dict[str, Any]:
        """Discard a draft (the compose tab's delete button, confirmed): it is removed for good."""
        draft = _draft(draft_id)
        client.delete(f"/api/messages/drafts/{draft_id}", not_found=f"Draft {draft_id} not found.")
        return {"deleted": True, "draft_id": draft_id, "subject": draft.get("subject")}
