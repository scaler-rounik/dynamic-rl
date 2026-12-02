"""Signing an agreement as yourself, and reusable agreement templates.

Signing is pinned to the app's current user: the tool takes no signer. It picks the
recipient row whose email is the current user's (as the signing view does) and
refuses when there is none, instead of falling back to another recipient's link.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp.client import BackendError, backend
from acrobat_mcp.tools._common import ToolFailure, app_now, current_user, read_only, write
from acrobat_mcp.tools.agreement_tools import SIGNATURE_TYPES, get_agreement_detail

# Shown as fixed text in the signing view: the app fills them from the signer and the clock.
AUTO_FILL_TYPES = {"recipient-email", "recipient-name", "date-of-signing"}


def register(mcp: FastMCP) -> None:
    # ------------------------------------------------------------------ #
    # Signing
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=write("Complete Agreement Signing", destructive=True))
    async def complete_agreement_signing(
        agreement_id: Annotated[
            str,
            Field(description="Id of an in-progress agreement that is waiting for your signature (list_agreements(waiting_for_me=true))."),
        ],
        signature: Annotated[
            str | None,
            Field(description="Your signature: your typed name, or a drawn signature as a PNG data URL. Used for every signature/initials field assigned to you, or as the end-of-document signature when none were placed."),
        ] = None,
        field_values: Annotated[
            dict[str, Any] | None,
            Field(description="Values for the other fields assigned to you, keyed by field id, e.g. {\"57\": \"Owner\"}. Checkboxes and radio buttons take true. Name, email and date-of-signing fields are filled in by the app and cannot be given."),
        ] = None,
    ) -> dict[str, Any]:
        """Sign (or, as an approver, approve) an agreement that is waiting for you, and submit
        (the signing view's Submit).

        You always sign as yourself: the recipient whose email is your own (get_current_user).
        Nobody can sign for another recipient, so an agreement on which you are not a pending
        recipient is refused; get_agreement shows who it is waiting for. Your recipient status
        becomes 'signed', the submitted field values are recorded and your signing link is used
        up; when every recipient has signed the agreement becomes 'completed'. Recipient-name,
        recipient-email and date-of-signing fields are filled in automatically with the name and
        email you were added under and today's date. Every required field assigned to you must have a value,
        and a signer (not an approver) with no signature field placed must give 'signature'.
        Drafts, canceled, declined, expired and completed agreements are rejected.
        """
        client = backend()
        detail = await get_agreement_detail(client, agreement_id)
        name = detail.get("name")
        status = detail.get("status")
        if status == "draft":
            raise ToolFailure(
                f"'{name}' is still a draft; send it (send_agreement_for_signature with draft_id) before it can be signed."
            )
        me = await current_user(client)
        my_email = str(me.get("email", "")).strip().lower()
        recipients = sorted(detail.get("recipients", []), key=lambda r: r.get("position", 0))
        mine = [r for r in recipients if str(r.get("email", "")).strip().lower() == my_email]
        waiting = [str(r.get("email")) for r in recipients if r.get("status") == "pending"]
        if not mine:
            raise ToolFailure(
                f"You ({me.get('email')}) are not a recipient of '{name}', so there is nothing for you to sign. "
                "Each recipient signs for themselves; nobody can sign on another person's behalf. "
                + (f"It is waiting for: {', '.join(waiting)}." if waiting else f"Agreement status: {status}.")
            )
        recipient = next((r for r in mine if r.get("status") == "pending" and r.get("sign_token")), None)
        if recipient is None:
            raise ToolFailure(
                f"'{name}' is not waiting for your signature (your status: {mine[0].get('status')}; agreement status: {status})."
                + (f" It is waiting for: {', '.join(waiting)}, who sign for themselves." if waiting else "")
            )

        token = recipient["sign_token"]
        view = await client.get(f"/api/sign/{token}")
        me_id = view["recipient"]["id"]
        my_fields = [f for f in view.get("fields", []) if f.get("recipient_id") in (None, me_id)]
        by_id = {int(f["id"]): f for f in my_fields}

        today = (await app_now(client)).strftime("%m/%d/%Y")
        values: dict[int, str] = {}
        for field in my_fields:
            if field["type"] == "recipient-email":
                values[field["id"]] = view["recipient"]["email"]
            elif field["type"] == "recipient-name":
                values[field["id"]] = view["recipient"]["name"]
            elif field["type"] == "date-of-signing":
                values[field["id"]] = today
        for key, value in (field_values or {}).items():
            try:
                field_key = int(str(key).strip())
            except ValueError as exc:
                raise ToolFailure(f"field_values key {key!r} is not a field id (a number).") from exc
            if field_key not in by_id:
                known = ", ".join(f"{f['id']} ({f['type']})" for f in my_fields) or "none"
                raise ToolFailure(
                    f"Field {field_key} is not one of your fields on this agreement. Your fields: {known}."
                )
            if by_id[field_key]["type"] in AUTO_FILL_TYPES:
                raise ToolFailure(
                    f"Field {field_key} ({by_id[field_key]['type']}) is filled in by the app with your name, "
                    "your email or today's date and cannot be set; leave it out of 'field_values'."
                )
            if value is True:
                values[field_key] = "true"
            elif value is False or value is None:
                values.pop(field_key, None)
            else:
                values[field_key] = str(value)

        has_signature_fields = any(f["type"] in SIGNATURE_TYPES for f in my_fields)
        is_approver = view["recipient"].get("role") == "approver"
        body: dict[str, Any] = {}
        if has_signature_fields:
            if signature and signature.strip():
                for field in my_fields:
                    if field["type"] in SIGNATURE_TYPES and not values.get(field["id"]):
                        values[field["id"]] = signature.strip()
        elif not is_approver:
            if not signature or not signature.strip():
                raise ToolFailure(
                    "No signature field was placed for you on this document, so 'signature' is required "
                    "(it becomes your end-of-document signature)."
                )
            body["signature_value"] = signature.strip()

        missing = [
            f"{f['id']} ({f.get('label') or f['type']})"
            for f in my_fields
            if f.get("required") and not str(values.get(f["id"], "")).strip()
        ]
        if missing:
            raise ToolFailure(
                "Required field(s) still need a value: " + ", ".join(missing)
                + ". Pass them in 'field_values' (or 'signature' for signature fields)."
            )

        body["submissions"] = [
            {"field_id": f["id"], "value": values[f["id"]]} for f in my_fields if values.get(f["id"])
        ]
        try:
            result = await client.request("POST", f"/api/sign/{token}/complete", json=body)
        except BackendError as exc:
            if exc.status == 410:
                # The backend compares the link's expiry with the real clock and refuses.
                expires = view.get("expires_at") or "an earlier date"
                raise ToolFailure(
                    f"{exc} Your signing link for '{name}' expired on {expires}, and the app does not accept "
                    "an expired link (the signing view fails the same way), so this agreement can no longer "
                    "be signed. Nothing was changed."
                ) from exc
            raise
        return {
            "agreement_id": agreement_id,
            "signed_as": result.get("recipient"),
            "agreement_status": result.get("agreement_status"),
            "submitted_fields": len(body["submissions"]),
            "used_at": result.get("used_at"),
        }

    # ------------------------------------------------------------------ #
    # Templates
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=read_only("List Agreement Templates"))
    async def list_agreement_templates() -> dict[str, Any]:
        """List your reusable e-sign templates (the Templates section of the Agreements sidebar):
        id, name, subject, message, reminder_frequency, file_id and field layout."""
        templates = (await backend().get("/api/v1/templates")).get("templates", [])
        return {"total": len(templates), "templates": templates}

    @mcp.tool(annotations=write("Create Template from Agreement", destructive=False))
    async def create_template_from_agreement(
        agreement_id: Annotated[str, Field(description="Id of an in-progress agreement.")],
        name: Annotated[
            str | None, Field(max_length=512, description="Template name. Default: the agreement's name.")
        ] = None,
    ) -> dict[str, Any]:
        """Create a reusable template from an in-progress agreement (Agreements > select >
        "Create a template").

        The template copies the agreement's file, subject, message, reminder frequency and
        field layout; recipients are not copied (a field keeps the position of the recipient it
        was for). The app offers this for in-progress agreements only; drafts and finished
        agreements are rejected. To save a template while sending, use
        send_agreement_for_signature(save_as_template=true).
        """
        client = backend()
        detail = await get_agreement_detail(client, agreement_id)
        if detail.get("status") != "in_progress":
            raise ToolFailure(
                f"A template can only be created from an in-progress agreement, but "
                f"'{detail.get('name')}' is {detail.get('status')}."
            )
        position_by_id = {r["id"]: r["position"] for r in detail.get("recipients", [])}
        template_name = (name or "").strip() or str(detail.get("name") or "")
        if not template_name:
            raise ToolFailure("The template needs a name.")
        payload: dict[str, Any] = {
            "name": template_name,
            "subject": detail.get("subject") or "",
            "message": detail.get("message") or "",
            "reminder_frequency": detail.get("reminder_frequency") or "None",
            "fields": [
                {
                    "type": f["type"],
                    "label": f["label"],
                    "recipient_index": position_by_id.get(f["recipient_id"]) if f.get("recipient_id") is not None else None,
                    "page_index": f["page_index"],
                    "x": f["x"],
                    "y": f["y"],
                    "w": f["w"],
                    "h": f["h"],
                    "required": f["required"],
                }
                for f in detail.get("fields", [])
            ],
        }
        if detail.get("file_id"):
            payload["file_id"] = detail["file_id"]
        return await client.request("POST", "/api/v1/templates", json=payload)
