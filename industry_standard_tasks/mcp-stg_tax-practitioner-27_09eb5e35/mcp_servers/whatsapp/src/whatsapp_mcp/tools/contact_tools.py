"""Contacts, starting conversations, and blocking."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import chat_view, contact_view, find_contact, require_text, ro, rw

_COUNTRIES_PATH = Path(__file__).resolve().parents[1] / "data" / "countries.json"

# Dial codes shared by several countries: the one the picker user most likely means.
_PRIMARY_ISO = {
    "+1": "US", "+7": "RU", "+39": "IT", "+44": "GB", "+47": "NO", "+61": "AU",
    "+212": "MA", "+262": "RE", "+590": "GP", "+599": "CW",
}


@lru_cache
def _countries() -> list[dict[str, str]]:
    """The app's country picker (iso, name, dial), in picker order."""
    try:
        return list(json.loads(_COUNTRIES_PATH.read_text(encoding="utf-8"))["countries"])
    except (OSError, ValueError, KeyError):
        return []


def _normalise_dial(country_code: str) -> str:
    digits = "".join(ch for ch in str(country_code) if ch.isdigit())
    if not 1 <= len(digits) <= 5:
        raise ToolError(
            f"'country_code' must be an international dial code such as '+91' or '+1' "
            f"(got '{country_code}')."
        )
    return f"+{digits}"


def _iso_for_dial(dial: str) -> Optional[str]:
    if dial in _PRIMARY_ISO:
        return _PRIMARY_ISO[dial]
    return next((c["iso"] for c in _countries() if c["dial"] == dial), None)


def _digits(phone: str, name: str = "phone") -> str:
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if not 4 <= len(digits) <= 20:
        raise ToolError(
            f"'{name}' must be the national number without the country code, 4-20 digits "
            f"(got '{phone}')."
        )
    return digits


def _split_phone(phone_e164: Optional[str], stored_iso: Optional[str]) -> tuple[str, Optional[str], str]:
    """Split a stored number into (dial, iso, national digits) the way the edit form seeds itself."""
    phone = phone_e164 or ""
    countries = _countries()
    if stored_iso:
        exact = next((c for c in countries if c["iso"] == stored_iso.upper()), None)
        if exact:
            rest = phone[len(exact["dial"]):] if phone.startswith(exact["dial"]) else phone.lstrip("+")
            return exact["dial"], exact["iso"], "".join(ch for ch in rest if ch.isdigit())
    if phone.startswith("+"):
        # Longest dial code first so "+1684" wins over "+1".
        for c in sorted(countries, key=lambda c: -len(c["dial"])):
            if phone.startswith(c["dial"]):
                rest = "".join(ch for ch in phone[len(c["dial"]):] if ch.isdigit())
                return c["dial"], _iso_for_dial(c["dial"]), rest
    return "", None, "".join(ch for ch in phone if ch.isdigit())


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Contacts"))
    async def list_contacts(
        query: Optional[str] = None,
        my_contacts_only: bool = False,
        include_blocked: bool = False,
    ) -> dict[str, Any]:
        """List the people the business can message, sorted by name.

        Use this to find a contact's id, JID ('<digits>@s.whatsapp.net') and
        phone number. `query` matches name or phone (case-insensitive).
        `my_contacts_only=true` keeps saved address-book contacts only. Blocked
        contacts are left out unless `include_blocked=true` (see also
        list_blocked_contacts).
        """
        contacts = await client.get("/v1/contacts", my_contacts_only=my_contacts_only)
        if include_blocked:
            blocked = await client.get("/v1/contacts/blocked")
            if my_contacts_only:
                blocked = [c for c in blocked if c.get("is_my_contact")]
            contacts = [*contacts, *blocked]
        if query and query.strip():
            needle = query.strip().lower()
            contacts = [
                c for c in contacts
                if any(
                    needle in str(c.get(k) or "").lower()
                    for k in ("saved_name", "push_name", "phone_e164", "jid")
                )
            ]
        return {"total": len(contacts), "contacts": [contact_view(c) for c in contacts]}

    @mcp.tool(annotations=ro("Get Contact"))
    async def get_contact(contact_id: str) -> dict[str, Any]:
        """Get one contact by id (name, phone, JID, blocked state), including blocked contacts."""
        return contact_view(await find_contact(contact_id)) or {}

    @mcp.tool(annotations=rw("Create Contact", destructive=False))
    async def create_contact(
        first_name: str,
        country_code: str,
        phone: str,
        last_name: Optional[str] = None,
        country_iso: Optional[str] = None,
    ) -> dict[str, Any]:
        """Save a new contact; its 1:1 chat is created with it.

        `first_name` is required (max 80 characters), `last_name` optional.
        `country_code` is the dial code ('+91', '+1', ...) and `phone` the
        national number without it (4-20 digits; spaces and dashes are
        ignored). The saved name is 'first last', the stored number is
        '+<code><phone>'. `country_iso` (2 letters, e.g. 'US') records which
        country was picked when several share a dial code; it is inferred when
        omitted. If a contact with this number already exists nothing is
        created and that contact is returned with `created=false` — use
        update_contact to change it.
        """
        first = require_text(first_name, "first_name", max_length=80)
        last = (last_name or "").strip() or None
        if last and len(last) > 80:
            raise ToolError("'last_name' must be at most 80 characters.")
        dial = _normalise_dial(country_code)
        digits = _digits(phone)
        iso = (country_iso or "").strip().upper() or _iso_for_dial(dial)
        if iso and len(iso) != 2:
            raise ToolError("'country_iso' must be a 2-letter country code such as 'US'.")

        jid = f"{dial[1:]}{digits}@s.whatsapp.net"
        existing = [
            c for c in [*await client.get("/v1/contacts"), *await client.get("/v1/contacts/blocked")]
            if c.get("jid") == jid
        ]
        if existing:
            return {
                "created": False,
                "note": "A contact with this phone number already exists; nothing was changed.",
                "contact": contact_view(existing[0]),
            }
        chat = await client.post(
            "/v1/contacts",
            {
                "first_name": first,
                "last_name": last,
                "country_code": dial,
                "country_iso": iso,
                "phone": digits,
                "sync": False,
            },
        )
        return {
            "created": True,
            "contact": contact_view(chat.get("contact")),
            "chat_id": chat.get("id"),
        }

    @mcp.tool(annotations=rw("Update Contact", destructive=True))
    async def update_contact(
        contact_id: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        country_code: Optional[str] = None,
        phone: Optional[str] = None,
        country_iso: Optional[str] = None,
    ) -> dict[str, Any]:
        """Edit a saved contact's name and/or phone number. Only the arguments you pass change.

        `first_name` cannot be blank; pass `last_name=''` to remove the last
        name. `country_code` is the dial code ('+91') and `phone` the national
        number without it. Changing the number changes the contact's JID, and
        the contact's 1:1 chat is retitled and re-pointed with it. A number
        already used by another contact is rejected.
        """
        contact = await find_contact(contact_id)
        dial0, iso0, rest0 = _split_phone(contact.get("phone_e164"), contact.get("country_iso"))
        saved_parts = (contact.get("saved_name") or "").split()
        if contact.get("first_name") is None and contact.get("last_name") is None:
            first0 = saved_parts[0] if saved_parts else ""
            last0 = " ".join(saved_parts[1:])
        else:
            first0 = contact.get("first_name") or ""
            last0 = contact.get("last_name") or ""

        first = require_text(first_name, "first_name", max_length=80) if first_name is not None else first0
        if not first.strip():
            raise ToolError("This contact has no first name yet; pass 'first_name'.")
        last = (last_name if last_name is not None else last0).strip() or None
        if last and len(last) > 80:
            raise ToolError("'last_name' must be at most 80 characters.")
        dial = _normalise_dial(country_code) if country_code is not None else dial0
        if not dial:
            raise ToolError(
                "This contact's stored number has no recognisable country code; pass "
                "'country_code' and 'phone'."
            )
        digits = _digits(phone) if phone is not None else rest0
        if not 4 <= len(digits) <= 20:
            raise ToolError("Pass 'phone': the national number must be 4-20 digits.")
        if country_iso is not None:
            iso = country_iso.strip().upper() or None
        elif country_code is not None and dial != dial0:
            iso = _iso_for_dial(dial)
        else:
            iso = iso0
        if iso and len(iso) != 2:
            raise ToolError("'country_iso' must be a 2-letter country code such as 'US'.")

        updated = await client.patch(
            f"/v1/contacts/{seg(contact_id, 'Contact')}",
            {
                "first_name": first.strip(),
                "last_name": last,
                "country_code": dial,
                "country_iso": iso,
                "phone": digits,
            },
        )
        return contact_view(updated) or {}

    @mcp.tool(annotations=rw("Delete Contact", destructive=True))
    async def delete_contact(contact_id: str) -> dict[str, Any]:
        """Permanently delete a contact together with its 1:1 chat and that chat's messages.

        This cannot be undone. To remove only the conversation and keep the
        contact, use delete_chat instead.
        """
        await client.delete(f"/v1/contacts/{seg(contact_id, 'Contact')}")
        return {"deleted": True, "contact_id": contact_id}

    @mcp.tool(annotations=rw("Start Chat with Contact", destructive=False))
    async def start_chat_with_contact(contact_id: str) -> dict[str, Any]:
        """Open the 1:1 chat with a saved contact, creating an empty chat if none exists yet.

        Safe to call repeatedly: an existing chat is returned unchanged. Use
        the returned chat id with send_text_message.
        """
        return chat_view(await client.post("/v1/chats/start-with-contact", {"contact_id": contact_id}))

    @mcp.tool(annotations=rw("Start Chat by Phone Number", destructive=False))
    async def start_chat_with_phone(phone_e164: str) -> dict[str, Any]:
        """Open the 1:1 chat for a phone number, creating it if needed — the person need not be a saved contact.

        `phone_e164` is the full international number, e.g. '+919876543210'.
        If the number is not a saved contact the chat is titled with the
        number. Safe to call repeatedly: an existing chat is returned.
        """
        digits = "".join(ch for ch in str(phone_e164) if ch.isdigit())
        if not 7 <= len(digits) <= 15:
            raise ToolError(
                "'phone_e164' must be a full international number with country code, "
                f"7-15 digits, e.g. '+919876543210' (got '{phone_e164}')."
            )
        return chat_view(await client.post("/v1/chats/start-with-phone", {"phone_e164": f"+{digits}"}))

    @mcp.tool(annotations=rw("Open Self Chat", destructive=False))
    async def open_self_chat() -> dict[str, Any]:
        """Open the signed-in user's own 'Message yourself' chat, creating it on first use.

        Returns the self-chat (titled '<name> (You)'); messages sent to it are notes to self.
        """
        return chat_view(await client.post("/v1/chats/start-self"))

    @mcp.tool(annotations=ro("List Blocked Contacts"))
    async def list_blocked_contacts() -> dict[str, Any]:
        """List the contacts the signed-in user has blocked (Settings > Privacy > Blocked contacts)."""
        blocked = await client.get("/v1/contacts/blocked")
        return {"total": len(blocked), "contacts": [contact_view(c) for c in blocked]}

    @mcp.tool(annotations=rw("Block Contact", destructive=True))
    async def block_contact(contact_id: str) -> dict[str, Any]:
        """Block a contact by contact id (the Blocked contacts panel's 'Add blocked contact').

        Blocked contacts disappear from list_contacts and show up in
        list_blocked_contacts. Blocking twice is harmless.
        """
        return contact_view(await client.post(f"/v1/contacts/{seg(contact_id, 'Contact')}/block")) or {}

    @mcp.tool(annotations=rw("Unblock Contact", destructive=True))
    async def unblock_contact(contact_id: str) -> dict[str, Any]:
        """Unblock a previously blocked contact by contact id."""
        return contact_view(await client.post(f"/v1/contacts/{seg(contact_id, 'Contact')}/unblock")) or {}

    @mcp.tool(annotations=rw("Block Contact from Chat", destructive=True))
    async def set_chat_contact_blocked(
        chat_id: str, blocked: bool = True, report: bool = False
    ) -> dict[str, Any]:
        """Block (or unblock) the person behind a 1:1 chat, as the chat header's Block action does.

        Works only for individual chats that have a contact; groups and
        channels are rejected. `blocked=false` unblocks. `report=true` also
        reports the chat while blocking ('Report and block').
        """
        chat = await client.post(
            f"/v1/chats/{seg(chat_id, 'Chat')}/block",
            {"blocked": blocked, "report": bool(report) if blocked else False},
        )
        return chat_view(chat)
