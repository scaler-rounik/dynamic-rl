"""E-signature agreements: list / get, drafts, sending, pre-fill, cancelling, reminders.

Signing and templates live in ``signing_tools``.
"""

from __future__ import annotations

import asyncio
import datetime
import re
from typing import Annotated, Any, Literal

import pymupdf
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from acrobat_mcp.client import BackendClient, BackendError, backend
from acrobat_mcp.profile import is_offered
from acrobat_mcp.tools._common import ToolFailure, contains, path_id, read_only, require_pdf, write

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

FieldType = Literal[
    "e-signature",
    "e-signature-block",
    "digital-signature",
    "stamp",
    "initials",
    "recipient-name",
    "recipient-email",
    "date",
    "date-of-signing",
    "text",
    "number",
    "radio-button",
    "checkbox",
    "transaction-number",
    "company",
    "title",
]
ReminderFrequency = Literal["None", "Every day", "Every business day", "Every two days", "Every week"]

# Palette label and default size in CSS pixels per field type
# (frontend/components/ESignMain/FieldPlacement.tsx + RequestEsignFlow.tsx).
_FIELD_DEFAULTS: dict[str, tuple[str, float, float]] = {
    "e-signature": ("E-signature", 240, 48),
    "e-signature-block": ("E-signature block", 280, 72),
    "digital-signature": ("Digital signature", 240, 48),
    "stamp": ("Stamp", 160, 72),
    "initials": ("Initials", 90, 36),
    "recipient-name": ("Recipient Name", 200, 36),
    "recipient-email": ("Recipient Email", 200, 36),
    "date": ("Date", 150, 36),
    "date-of-signing": ("Date of signing", 150, 36),
    "text": ("Text", 160, 36),
    "number": ("Number", 120, 36),
    "radio-button": ("Radio button", 28, 28),
    "checkbox": ("Checkbox", 28, 28),
    "transaction-number": ("Transaction number", 280, 36),
    "company": ("Company", 180, 36),
    "title": ("Title", 150, 36),
}
SIGNATURE_TYPES = {"e-signature", "initials", "digital-signature", "e-signature-block", "stamp"}
_VIEWER_ZOOM = 1.4

AgreementId = Annotated[str, Field(description="Agreement id from list_agreements.")]


class Recipient(BaseModel):
    """One person who must act on the agreement, in signing order."""

    email: str = Field(description="Recipient's email address (must be a valid address).")
    name: str = Field(default="", max_length=255, description="Recipient's display name.")
    role: Literal["signer", "approver"] = Field(
        default="signer", description="'signer' signs the document; 'approver' only approves."
    )


class PlacedField(BaseModel):
    """A form field placed on the document for a recipient to fill."""

    type: FieldType = Field(description="Field type from the prepare panel.")
    recipient_index: int | None = Field(
        default=0,
        ge=0,
        description="Position (0-based) in 'recipients' of who fills it; null for anyone.",
    )
    page: int = Field(default=1, ge=1, description="1-based page number.")
    x: float = Field(ge=0, le=1, description="Left edge, 0..1 of page width.")
    y: float = Field(ge=0, le=1, description="Top edge, 0..1 of page height.")
    w: float | None = Field(default=None, gt=0, le=1, description="Width as a page fraction. Default: the app's size for the type.")
    h: float | None = Field(default=None, gt=0, le=1, description="Height as a page fraction. Default: the app's size for the type.")
    label: str | None = Field(default=None, max_length=255, description="Label. Default: the type's palette label.")
    required: bool = Field(default=False, description="Whether the recipient must fill it. Fields are optional unless set.")
    value: str | None = Field(default=None, description="Optional pre-filled value.")


def _strip_extension(name: str) -> str:
    dot = name.rfind(".")
    return name[:dot] if dot > 0 else name


def _recipients_payload(recipients: list[Recipient]) -> list[dict[str, Any]]:
    out = []
    seen: set[str] = set()
    for index, recipient in enumerate(recipients):
        email = recipient.email.strip().lower()
        if not _EMAIL_RE.match(email):
            raise ToolFailure(f"recipients[{index}].email {recipient.email!r} is not a valid email address.")
        if email in seen:
            raise ToolFailure(f"recipients[{index}].email {email!r} is listed more than once.")
        seen.add(email)
        out.append({"email": email, "name": recipient.name.strip(), "role": recipient.role})
    return out


async def _page_sizes(client: BackendClient, file_id: str) -> list[tuple[float, float]]:
    content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as doc:
            return [(page.rect.width, page.rect.height) for page in doc]
    except Exception as exc:
        raise ToolFailure(f"Could not read the PDF to place fields ({exc}).") from exc


async def _fields_payload(
    client: BackendClient,
    file_id: str | None,
    fields: list[PlacedField],
    recipient_count: int,
) -> list[dict[str, Any]]:
    if not fields:
        return []
    sizes = await _page_sizes(client, file_id) if file_id else []
    out = []
    for index, field in enumerate(fields):
        if field.recipient_index is not None and field.recipient_index >= recipient_count:
            raise ToolFailure(
                f"fields[{index}].recipient_index is {field.recipient_index} but there are only "
                f"{recipient_count} recipient(s) (indexes start at 0)."
            )
        if sizes and field.page > len(sizes):
            raise ToolFailure(
                f"fields[{index}].page is {field.page} but the document has {len(sizes)} page(s)."
            )
        label, default_w, default_h = _FIELD_DEFAULTS[field.type]
        page_w, page_h = sizes[field.page - 1] if sizes else (612.0, 792.0)
        width = field.w if field.w is not None else min(1.0, default_w / (page_w * _VIEWER_ZOOM))
        height = field.h if field.h is not None else min(1.0, default_h / (page_h * _VIEWER_ZOOM))
        item: dict[str, Any] = {
            "type": field.type,
            "label": field.label if field.label is not None else label,
            "recipient_index": field.recipient_index,
            "page_index": field.page,
            "x": max(0.0, min(1.0 - width, field.x)),
            "y": max(0.0, min(1.0 - height, field.y)),
            "w": width,
            "h": height,
            "required": field.required,
        }
        if field.value is not None:
            item["value"] = field.value
        out.append(item)
    return out


def _fields_from_detail(
    detail: dict[str, Any], recipient_count: int, *, keep_values: bool
) -> list[dict[str, Any]]:
    """The agreement's current fields as a create payload, bound to recipients by position.

    The prepare screen re-sends fields without their pre-filled values; ``keep_values``
    keeps them for the case where only the recipients of a draft are being replaced.
    """
    position_by_id = {r["id"]: r["position"] for r in detail.get("recipients", [])}
    out = []
    for field in detail.get("fields", []):
        index = position_by_id.get(field.get("recipient_id")) if field.get("recipient_id") is not None else None
        if index is not None and index >= recipient_count:
            index = None
        out.append(
            {
                "type": field["type"],
                "label": field["label"],
                "recipient_index": index,
                "page_index": field["page_index"],
                "x": field["x"],
                "y": field["y"],
                "w": field["w"],
                "h": field["h"],
                "required": field["required"],
                **({"value": field["value"]} if keep_values and field.get("value") is not None else {}),
            }
        )
    return out


def _shorten(value: Any, full: bool) -> Any:
    """Drawn signatures are long data URLs; keep results readable unless asked for all of it."""
    if not full and isinstance(value, str) and len(value) > 200:
        return value[:60] + f"... ({len(value)} chars; pass full_values=true to get all of it)"
    return value


def public_detail(detail: dict[str, Any], *, full_values: bool = False) -> dict[str, Any]:
    """Agreement detail as tools return it: no signing links, long signature images shortened.

    The signing link of a recipient lets whoever holds it sign as that person, so it never
    leaves the server. ``waiting_for`` names the recipients who have not acted yet; whether
    *you* can sign is ``is_waiting_for_you`` (the backend's own flag).
    """
    out = dict(detail)
    recipients = []
    for recipient in detail.get("recipients", []):
        item = {k: v for k, v in recipient.items() if k != "sign_token"}
        item["signature_value"] = _shorten(item.get("signature_value"), full_values)
        recipients.append(item)
    out["recipients"] = recipients
    out["waiting_for"] = [r.get("email") for r in recipients if r.get("status") == "pending"]
    fields = []
    for field in detail.get("fields", []):
        item = dict(field)
        for key in ("value", "submitted_value"):
            item[key] = _shorten(item.get(key), full_values)
        fields.append(item)
    out["fields"] = fields
    return out


async def get_agreement_detail(client: BackendClient, agreement_id: str) -> dict[str, Any]:
    return await client.get(f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}")


async def _require_draft(client: BackendClient, agreement_id: str, action: str) -> dict[str, Any]:
    detail = await get_agreement_detail(client, agreement_id)
    if detail.get("status") != "draft":
        raise ToolFailure(
            f"{action} only works on draft agreements, but '{detail.get('name')}' is {detail.get('status')}."
        )
    return detail


def register(mcp: FastMCP) -> None:
    # ------------------------------------------------------------------ #
    # Reads
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=read_only("List Agreements"))
    async def list_agreements(
        status: Annotated[
            Literal["draft", "in_progress", "completed", "canceled", "declined", "expired"] | None,
            Field(description="Only agreements in this status. 'in_progress' means sent and awaiting signatures."),
        ] = None,
        name_contains: Annotated[
            str | None,
            Field(
                description="Fragment to look for in the agreement name: case, spaces and punctuation are "
                "ignored (a hyphen finds a dash); the fragment must be unbroken."
            ),
        ] = None,
        waiting_for_me: Annotated[
            bool, Field(description="Only agreements waiting for your own signature.")
        ] = False,
        file_id: Annotated[
            str | None,
            Field(description="Only agreements made from this file (id from list_files). Use it to find the agreement, and so the signed values, that belongs to a PDF."),
        ] = None,
        recipient_contains: Annotated[
            str | None,
            Field(description="Only agreements with a recipient whose email or name contains this fragment (case, spaces and punctuation ignored)."),
        ] = None,
        include_recipients: Annotated[
            bool,
            Field(description="Also return each agreement's file_id and its recipients with their signing status. Always on when file_id or recipient_contains is given."),
        ] = False,
    ) -> dict[str, Any]:
        """List your e-signature agreements, newest first (the Agreements page and its filters).

        Each row has id, name, status (draft / in_progress / completed / canceled / declined /
        expired), sent_at, the sender (sender_name, sender_email), completed_count of
        total_count recipients and is_waiting_for_you.
        With include_recipients (or a file_id / recipient_contains filter) each row also has
        file_id and recipients: email, name, role, status (pending / signed / declined /
        bounced) and signed_at, in signing order. get_agreement returns one agreement in full,
        including the values recipients entered. When the filters leave nothing, 'note' says
        which filters were applied.
        """
        client = backend()
        rows = (await client.get("/api/v1/agreements")).get("agreements", [])
        name_matches = contains(name_contains)
        out = [
            row
            for row in rows
            if (status is None or row.get("status") == status)
            and name_matches(row.get("name"))
            and (not waiting_for_me or row.get("is_waiting_for_you"))
        ]
        who = (recipient_contains or "").strip()
        is_recipient = contains(who)
        if include_recipients or file_id is not None or who:
            # The list route has no file or recipients; the detail route (what the page loads
            # when a row is selected) does.
            details = await asyncio.gather(*(get_agreement_detail(client, row["id"]) for row in out))
            enriched = []
            for row, detail in zip(out, details):
                recipients = [
                    {key: r.get(key) for key in ("email", "name", "role", "status", "position", "signed_at")}
                    for r in sorted(detail.get("recipients", []), key=lambda r: r.get("position", 0))
                ]
                if file_id is not None and detail.get("file_id") != file_id:
                    continue
                if who and not any(is_recipient(r.get("email")) or is_recipient(r.get("name")) for r in recipients):
                    continue
                enriched.append({**row, "file_id": detail.get("file_id"), "recipients": recipients})
            out = enriched
        result: dict[str, Any] = {"total": len(out), "agreements": out}
        if not out:
            applied = [
                f"{key}={value!r}"
                for key, value in (
                    ("status", status),
                    ("name_contains", (name_contains or "").strip()),
                    ("waiting_for_me", waiting_for_me),
                    ("file_id", file_id),
                    ("recipient_contains", who),
                )
                if value not in (None, "", False)
            ]
            if applied:
                result["note"] = (
                    f"No agreement matches {', '.join(applied)} (of {len(rows)} agreement(s) in all). "
                    "name_contains and recipient_contains match one unbroken fragment, with case, spaces and "
                    "punctuation ignored; file_id is the file an agreement was made from. Leave a filter out "
                    "to widen the list."
                )
        return result

    @mcp.tool(annotations=read_only("Get Agreement"))
    async def get_agreement(
        agreement_id: AgreementId,
        full_values: Annotated[
            bool,
            Field(description="Return long values (drawn signatures stored as image data URLs) in full instead of shortened."),
        ] = False,
    ) -> dict[str, Any]:
        """Get one agreement in full: who signed, and what they entered.

        Returns its name, status, sender, sent_at, completed_at and cancelled_at; the file
        (file_id), subject, message and reminder frequency; 'recipients' in
        signing order (id, email, name, role signer/approver, status pending / signed / declined /
        bounced, signed_at, bounced_at, and signature_value when they signed at the end of the
        document); 'waiting_for' (emails still pending) and is_waiting_for_you; 'fields' placed
        on the document (id, type, label, page_index = the 1-based page, x / y / w / h as page
        fractions, required, recipient_id of who fills it, 'value' = what the sender pre-filled,
        'submitted_value' = what the recipient entered or signed with when signing); and the
        'activity' log, newest first. The document's own text is read with get_pdf_text(file_id).
        """
        return public_detail(await get_agreement_detail(backend(), agreement_id), full_values=full_values)

    @mcp.tool(annotations=read_only("Get Draft Agreement for File"))
    async def get_draft_agreement_for_file(
        file_id: Annotated[str, Field(description="File id from list_files.")],
    ) -> dict[str, Any]:
        """Find the most recent draft agreement attached to a file, with its fields. This is the
        draft whose fields the Viewer shows for pre-filling. Returns draft: null when none."""
        detail = await backend().get(f"/api/v1/agreements/by-file/{path_id(file_id, 'File')}/draft")
        return {"file_id": file_id, "draft": public_detail(detail) if detail else None}

    # ------------------------------------------------------------------ #
    # Send / drafts
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=write("Send Agreement for E-Signature", destructive=True))
    async def send_agreement_for_signature(
        file_id: Annotated[
            str | None,
            Field(description="Id of the PDF to send (from list_files). Required unless draft_id is given."),
        ] = None,
        recipients: Annotated[
            list[Recipient] | None,
            Field(min_length=1, description="Who must sign or approve, in order. At least one. Required unless draft_id is given."),
        ] = None,
        fields: Annotated[
            list[PlacedField] | None,
            Field(description="Fields placed on the document. Omit to let signers sign at the end of the document (or, with draft_id, to keep the draft's fields)."),
        ] = None,
        name: Annotated[
            str | None, Field(max_length=512, description="Agreement name. Default: the file name without its extension.")
        ] = None,
        subject: Annotated[
            str | None, Field(description='Email subject. Default: Signature requested on "<file name without extension>".')
        ] = None,
        message: Annotated[
            str | None, Field(description="Message to recipients. Default: 'Please review and sign the agreement.'")
        ] = None,
        reminder_frequency: Annotated[
            ReminderFrequency, Field(description="How often to remind recipients.")
        ] = "None",
        save_as_template: Annotated[
            bool, Field(description="Also save this agreement's file, fields, subject, message and reminder as a reusable template.")
        ] = False,
        template_name: Annotated[
            str | None, Field(max_length=512, description="Name for that template. Default: the agreement name.")
        ] = None,
        draft_id: Annotated[
            str | None,
            Field(description="Send a saved draft: its file, recipients and fields are used unless you pass your own, and the draft is deleted once the send succeeds. The draft's own name, subject and message are not reused (the app's Review & send dialog starts from the file name too): pass name / subject / message to set them."),
        ] = None,
    ) -> dict[str, Any]:
        """Send a PDF to one or more recipients for e-signature (E-Sign > Request e-signatures:
        pick file, add recipients, place fields, Review & send).

        Creates the agreement, one signing link per recipient and "created"/"sent" activity
        entries. Every recipient needs a valid, distinct email; role is 'signer' (default) or
        'approver'. reminder_frequency is one of None / Every day / Every business day /
        Every two days / Every week. The new agreement's status is 'in_progress' (the app's
        value for "sent, awaiting signatures"). Deleted or non-PDF files are rejected, and so is
        a file that was shared with you (the app sends only a copy of your own).
        To send a saved draft pass draft_id; values pre-filled on the draft are not carried
        into the sent agreement (the app does not carry them either).
        """
        client = backend()
        draft: dict[str, Any] | None = None
        if draft_id is not None:
            draft = await _require_draft(client, draft_id, "Completing a draft")
        file_id = file_id or (draft or {}).get("file_id")
        if not file_id:
            raise ToolFailure("'file_id' is required (or pass 'draft_id' of a draft that has a file).")
        meta = await require_pdf(client, file_id, "Sending for signature", own=True)
        if recipients is not None:
            recipient_rows = _recipients_payload(recipients)
        elif draft and draft.get("recipients"):
            ordered = sorted(draft["recipients"], key=lambda r: r["position"])
            recipient_rows = [
                {"email": r["email"], "name": r["name"], "role": r.get("role") or "signer"} for r in ordered
            ]
        else:
            raise ToolFailure("'recipients' is required: give at least one recipient with an email.")
        if fields is not None:
            field_rows = await _fields_payload(client, file_id, fields, len(recipient_rows))
        elif draft:
            field_rows = _fields_from_detail(draft, len(recipient_rows), keep_values=False)
        else:
            field_rows = []

        base_name = _strip_extension(str(meta.get("name", "")))
        agreement_name = (name or "").strip() or base_name
        payload: dict[str, Any] = {
            "file_id": file_id,
            "recipients": recipient_rows,
            "message": message if message is not None else "Please review and sign the agreement.",
            "name": agreement_name,
            "subject": (subject or "").strip() or f'Signature requested on "{base_name}"',
            "reminder_frequency": reminder_frequency,
        }
        if field_rows:
            payload["fields"] = field_rows
        if save_as_template:
            payload["save_as_template"] = True
            if template_name and template_name.strip():
                payload["template_name"] = template_name.strip()
        created = await client.request("POST", "/api/v1/agreements", json=payload)
        result = public_detail(created)
        if draft_id is not None:
            # Same clean-up the UI does once the real agreement exists.
            await client.request("DELETE", f"/api/v1/agreements/{path_id(draft_id, 'Agreement')}")
            result["deleted_draft_id"] = draft_id
        return result

    @mcp.tool(annotations=write("Save Agreement Draft", destructive=False))
    async def save_agreement_draft(
        file_id: Annotated[str, Field(description="Id of the PDF the draft is for (from list_files).")],
        recipients: Annotated[
            list[Recipient] | None, Field(description="Recipients chosen so far, in order.")
        ] = None,
        fields: Annotated[
            list[PlacedField] | None, Field(description="Fields placed so far.")
        ] = None,
        name: Annotated[
            str | None, Field(max_length=512, description="Draft name. Default: the file's name.")
        ] = None,
        subject: Annotated[str | None, Field(description="Email subject, if already decided.")] = None,
        message: Annotated[str | None, Field(description="Message to recipients, if already decided.")] = None,
        reminder_frequency: Annotated[
            ReminderFrequency, Field(description="Reminder frequency, if already decided.")
        ] = "None",
    ) -> dict[str, Any]:
        """Save a partly prepared e-sign request as a draft agreement (status 'draft').

        This is what happens when you confirm recipients and move to "Prepare document", or
        choose Save when closing an unfinished e-sign flow. The draft appears under Drafts on
        the Agreements page and can be changed with update_agreement_draft, pre-filled with
        prefill_agreement_field, sent with send_agreement_for_signature(draft_id=...) or
        removed with delete_draft_agreement.
        """
        client = backend()
        await require_pdf(client, file_id, "Preparing an agreement", own=True)
        recipient_rows = _recipients_payload(recipients or [])
        field_rows = await _fields_payload(client, file_id, fields or [], len(recipient_rows))
        payload: dict[str, Any] = {"file_id": file_id, "recipients": recipient_rows}
        if field_rows:
            payload["fields"] = field_rows
        if name and name.strip():
            payload["name"] = name.strip()
        if subject is not None:
            payload["subject"] = subject
        if message is not None:
            payload["message"] = message
        if reminder_frequency != "None":
            payload["reminder_frequency"] = reminder_frequency
        return public_detail(await client.request("POST", "/api/v1/agreements/draft", json=payload))

    @mcp.tool(annotations=write("Update Agreement Draft", destructive=True))
    async def update_agreement_draft(
        agreement_id: Annotated[str, Field(description="Id of a draft agreement (list_agreements with status 'draft').")],
        name: Annotated[str | None, Field(max_length=512, description="New draft name.")] = None,
        subject: Annotated[str | None, Field(description="New email subject.")] = None,
        message: Annotated[str | None, Field(description="New message to recipients.")] = None,
        reminder_frequency: Annotated[
            ReminderFrequency | None, Field(description="New reminder frequency.")
        ] = None,
        recipients: Annotated[
            list[Recipient] | None,
            Field(description="Replaces ALL recipients with this list. Existing fields stay with the recipient in the same position unless you also pass 'fields'."),
        ] = None,
        fields: Annotated[
            list[PlacedField] | None,
            Field(description="Replaces ALL placed fields with this list (an empty list removes them)."),
        ] = None,
        file_id: Annotated[str | None, Field(description="Switch the draft to another PDF.")] = None,
    ) -> dict[str, Any]:
        """Update a draft agreement: its name, subject, message, reminder, recipients and/or
        fields. Only the arguments you give change, but 'recipients' and 'fields' each replace
        the whole list (whole-document semantics). The draft's updated_at is refreshed.
        Only drafts can be updated; sent agreements are rejected.
        """
        if all(v is None for v in (name, subject, message, reminder_frequency, recipients, fields, file_id)):
            raise ToolFailure("Nothing to change: give at least one field to update.")
        client = backend()
        current = await _require_draft(client, agreement_id, "Updating")
        payload: dict[str, Any] = {}
        if file_id is not None:
            await require_pdf(client, file_id, "Preparing an agreement", own=True)
            payload["file_id"] = file_id
        if name is not None:
            if not name.strip():
                raise ToolFailure("'name' cannot be blank.")
            payload["name"] = name.strip()
        if subject is not None:
            payload["subject"] = subject
        if message is not None:
            payload["message"] = message
        if reminder_frequency is not None:
            payload["reminder_frequency"] = reminder_frequency
        recipient_count = len(current.get("recipients", []))
        if recipients is not None:
            payload["recipients"] = _recipients_payload(recipients)
            recipient_count = len(payload["recipients"])
        if fields is not None:
            target_file = file_id or current.get("file_id")
            payload["fields"] = await _fields_payload(client, target_file, fields, recipient_count)
        elif recipients is not None and current.get("fields"):
            # Recipients are replaced row by row; re-send the placed fields so they stay
            # bound to the recipient in the same position (the prepare screen does the same).
            payload["fields"] = _fields_from_detail(current, recipient_count, keep_values=True)
        updated = await client.request("PUT", f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}", json=payload)
        return public_detail(updated)

    @mcp.tool(annotations=write("Delete Draft Agreement", destructive=True))
    async def delete_draft_agreement(
        agreement_id: Annotated[str, Field(description="Id of a draft agreement.")],
    ) -> dict[str, Any]:
        """Permanently delete a draft agreement with its recipients, fields and activity (the red
        "Cancel" button on a draft). Only drafts can be deleted this way; to stop an
        agreement that was already sent use cancel_agreement."""
        client = backend()
        detail = await _require_draft(client, agreement_id, "Deleting")
        await client.request("DELETE", f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}")
        return {"deleted": True, "agreement_id": agreement_id, "name": detail.get("name")}

    @mcp.tool(annotations=write("Pre-fill Agreement Field", destructive=True))
    async def prefill_agreement_field(
        agreement_id: Annotated[str, Field(description="Id of a draft agreement.")],
        field_id: Annotated[int, Field(description="Field id from get_agreement (fields[].id).")],
        value: Annotated[
            str | int | float | bool | None,
            Field(
                description="The value. Text: any text. Number: a number. Date: dd/mm/yyyy. "
                "Checkbox / radio button: true or false. Null or '' clears the field."
            ),
        ],
    ) -> dict[str, Any]:
        """Pre-fill a field of a draft agreement on the sender's side, before sending (typing into
        a field overlay in the Viewer).

        The value is stored the way the app stores it for the field's type: numbers with five
        decimals (e.g. '12.50000'), dates as dd/mm/yyyy, checked boxes as 'on'. Needs a draft
        agreement that has placed fields; sent agreements are rejected.
        """
        client = backend()
        detail = await _require_draft(client, agreement_id, "Pre-filling")
        field = next((f for f in detail.get("fields", []) if f.get("id") == field_id), None)
        if field is None:
            known = ", ".join(f"{f.get('id')} ({f.get('type')})" for f in detail.get("fields", [])) or "none"
            raise ToolFailure(f"No field with id {field_id} on this draft. Its fields: {known}.")
        field_type = field.get("type")
        stored: str | None
        if value is None or value == "" or value is False:
            stored = None
        elif field_type in ("checkbox", "radio-button"):
            if value is True or str(value).strip().lower() in ("on", "true", "yes", "checked", "1"):
                stored = "on"
            elif str(value).strip().lower() in ("off", "false", "no", "unchecked", "0"):
                stored = None
            else:
                raise ToolFailure(f"A {field_type} field takes true or false (got {value!r}).")
        elif value is True:
            raise ToolFailure(f"A {field_type} field needs a text value, not true/false.")
        elif field_type == "number":
            try:
                stored = f"{float(str(value).strip()):.5f}"
            except ValueError as exc:
                raise ToolFailure(f"A number field needs a numeric value (got {value!r}).") from exc
        elif field_type == "date":
            text = str(value).strip()
            iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
            if iso:
                text = f"{iso.group(3)}/{iso.group(2)}/{iso.group(1)}"
            match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
            if not match:
                raise ToolFailure(f"A date field needs dd/mm/yyyy (got {value!r}).")
            day, month, year = (int(g) for g in match.groups())
            try:
                datetime.date(year, month, day)
            except ValueError as exc:
                raise ToolFailure(f"{value!r} is not a real calendar date (expected dd/mm/yyyy).") from exc
            stored = f"{day:02d}/{month:02d}/{year:04d}"
        else:
            stored = str(value)
        updated = await client.request(
            "PATCH",
            f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}/fields/{path_id(field_id, 'Field')}",
            json={"value": stored},
        )
        new_field = next((f for f in updated.get("fields", []) if f.get("id") == field_id), None)
        return {"agreement_id": agreement_id, "field": new_field, "stored_value": stored}

    # ------------------------------------------------------------------ #
    # Sent agreements
    # ------------------------------------------------------------------ #

    @mcp.tool(annotations=write("Cancel Agreement", destructive=True))
    async def cancel_agreement(
        agreement_id: Annotated[str, Field(description="Id of an in-progress agreement.")],
        reason: Annotated[str, Field(description="Optional reason, recorded in the activity log.")] = "",
    ) -> dict[str, Any]:
        """Cancel an agreement that was sent but is not finished (Agreements > select > Cancel
        Agreement > Cancel agreement).

        Status becomes 'canceled', cancelled_at is set and a 'cancelled' activity entry is
        logged with the reason. Drafts, completed, declined, expired and already canceled
        agreements are rejected: a draft was never sent, so there is nothing to cancel.
        """
        try:
            updated = await backend().request(
                "POST", f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}/cancel", json={"reason": reason}
            )
        except BackendError as exc:
            if exc.status == 409 and "already draft" in str(exc):
                remove = "; use delete_draft_agreement to remove it" if is_offered("delete_draft_agreement") else ""
                raise ToolFailure(
                    f"{exc} A draft has not been sent, so there is nothing to cancel{remove}."
                ) from exc
            raise
        return public_detail(updated)

    @mcp.tool(annotations=write("Send Agreement Reminder", destructive=False))
    async def send_agreement_reminder(
        agreement_id: Annotated[str, Field(description="Id of an in-progress agreement.")],
        note: Annotated[str, Field(max_length=2000, description="Optional note to include with the reminder.")] = "",
    ) -> dict[str, Any]:
        """Send a reminder for an in-progress agreement (Agreements > select > Reminders > Send).

        The reminder goes to the next recipient who has not signed and is logged as a 'sent'
        activity entry ("Reminder sent to <email>: <note>"). Only in-progress agreements with
        a pending recipient can be reminded; others are rejected.
        """
        updated = await backend().request(
            "POST", f"/api/v1/agreements/{path_id(agreement_id, 'Agreement')}/remind", json={"note": note}
        )
        detail = public_detail(updated)
        latest = detail.get("activity", [None])[0]
        return {"agreement_id": agreement_id, "reminder": latest, "status": detail.get("status")}
