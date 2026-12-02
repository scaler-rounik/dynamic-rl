"""Signature tools (Settings > Accounts > Signatures): list, create, edit, delete and the two
default-signature menus ("For new messages", "For replies/forwards")."""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, compose, mailbox
from outlook_mcp.tools._common import additive, html_to_text, mutating, read_only

_NAME_MAX = 32  # the "Edit signature name" box's maxLength
DefaultKind = Literal["new_messages", "replies_forwards"]


def _view(sig: dict[str, Any], with_content: bool = True) -> dict[str, Any]:
    out = {
        "signature_id": sig["id"], "name": sig["name"],
        "default_for_new_messages": bool(sig.get("is_default_new")),
        "default_for_replies_forwards": bool(sig.get("is_default_reply")),
    }
    if with_content:
        out["content_html"] = sig.get("content_html") or ""
        out["content_text"] = html_to_text(sig.get("content_html") or "")
    return out


def _check_name(name: str, sigs: list[dict[str, Any]], editing: int | None = None) -> str:
    trimmed = (name or "").strip()
    if not trimmed:
        raise ToolError("The signature name is empty.")
    if len(trimmed) > _NAME_MAX:
        raise ToolError(f"The signature name is longer than {_NAME_MAX} characters (the name box stops at {_NAME_MAX}).")
    clash = [s for s in sigs if s["id"] != editing and str(s["name"]).strip().lower() == trimmed.lower()]
    if clash:
        raise ToolError(f"A signature named '{clash[0]['name']}' already exists; signature names are unique.")
    return trimmed


def _content(content: str, content_is_html: bool) -> str:
    return content if content_is_html else compose.text_to_html(content)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Signatures"))
    def list_signatures() -> dict[str, Any]:
        """The mailbox's email signatures with their content and which one is the default for new
        messages and for replies / forwards."""
        sigs = mailbox.signatures()
        return {
            "signatures": [_view(s) for s in sigs],
            "count": len(sigs),
            "default_for_new_messages": next((s["name"] for s in sigs if s.get("is_default_new")), None),
            "default_for_replies_forwards": next((s["name"] for s in sigs if s.get("is_default_reply")), None),
        }

    @mcp.tool(annotations=additive("Create Signature"))
    def create_signature(
        name: str,
        content: str,
        content_is_html: bool = False,
        default_for_new_messages: bool = False,
        default_for_replies_forwards: bool = False,
    ) -> dict[str, Any]:
        """Create a signature (+ New signature: name, content, the two default checkboxes, Save).

        Args:
            name: unique name, at most 32 characters.
            content: the signature text; each line becomes a paragraph (content_is_html=true: HTML).
            default_for_new_messages / default_for_replies_forwards: make it the default (replaces
                the current default).
        """
        sigs = mailbox.signatures()
        body = {
            "name": _check_name(name, sigs),
            "content_html": _content(content, content_is_html),
            "is_default_new": default_for_new_messages,
            "is_default_reply": default_for_replies_forwards,
        }
        created = client.post("/api/signatures", body)
        return {"created": True, **_view(created)}

    @mcp.tool(annotations=mutating("Update Signature"))
    def update_signature(
        signature: str,
        new_name: str | None = None,
        content: str | None = None,
        content_is_html: bool = False,
        default_for_new_messages: bool | None = None,
        default_for_replies_forwards: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a signature (select it, change name / content / default checkboxes, Save).

        signature: id or name. content replaces the whole content (each line a paragraph, or HTML
        with content_is_html=true). What you leave out stays as it is.
        """
        sigs = mailbox.signatures()
        sig = mailbox.resolve_signature(signature, sigs)
        body = {
            "name": _check_name(new_name, sigs, int(sig["id"])) if new_name is not None else sig["name"],
            "content_html": _content(content, content_is_html) if content is not None else (sig.get("content_html") or ""),
            "is_default_new": bool(sig.get("is_default_new")) if default_for_new_messages is None else default_for_new_messages,
            "is_default_reply": bool(sig.get("is_default_reply")) if default_for_replies_forwards is None else default_for_replies_forwards,
        }
        updated = client.patch(f"/api/signatures/{sig['id']}", body)
        return {"updated": True, **_view(updated)}

    @mcp.tool(annotations=mutating("Delete Signature"))
    def delete_signature(signature: str) -> dict[str, Any]:
        """Delete a signature (its bin icon in Settings > Accounts > Signatures). signature: id or name."""
        sig = mailbox.resolve_signature(signature)
        client.delete(f"/api/signatures/{sig['id']}")
        return {"deleted": True, "signature_id": sig["id"], "name": sig["name"]}

    @mcp.tool(annotations=mutating("Set Default Signature"))
    def set_default_signature(kind: DefaultKind, signature: str | None) -> dict[str, Any]:
        """Choose the default signature in the 'Default signatures' section, or 'No signature'.

        Args:
            kind: new_messages ('For new messages') or replies_forwards ('For replies/forwards').
            signature: id or name of the signature; null for 'No signature' (no default).
        """
        sigs = mailbox.signatures()
        if signature is None or str(signature).strip().lower() in ("", "no signature", "none"):
            client.delete("/api/signatures/defaults/new" if kind == "new_messages" else "/api/signatures/defaults/reply")
            after = mailbox.signatures()
            return {"default_cleared": kind, "signatures": [_view(s, False) for s in after]}
        sig = mailbox.resolve_signature(signature, sigs)
        path = "set-default-new" if kind == "new_messages" else "set-default-reply"
        client.patch(f"/api/signatures/{sig['id']}/{path}")
        after = mailbox.signatures()
        return {"default_set": kind, "signature": sig["name"], "signatures": [_view(s, False) for s in after]}
