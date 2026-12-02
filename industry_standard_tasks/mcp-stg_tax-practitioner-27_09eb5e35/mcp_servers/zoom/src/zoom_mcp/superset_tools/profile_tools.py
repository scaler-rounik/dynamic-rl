"""Profile tools: the signed-in user's personal information and preferences.

Everything is one route, ``PATCH /api/v1/users/me``; the backend stores what it is sent. The
checks a user meets in the profile page's editors (allowed characters, digit counts, dropdown
values) live in the frontend, so they are reproduced here before the call.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools._common import fail, mutating, ro, run, ui_constants

PhoneLabel = Literal["Mobile", "Work", "Home", "Other"]
_ZMAIL_DOMAIN = "@zmail.com"
_PROFILE_FIELDS = (
    "first_name", "last_name", "display_name", "name_pronunciation",
    "location", "company", "department", "job_title", "manager",
)


def _me() -> dict[str, Any]:
    return client.get("/api/v1/users/me")


def _save(payload: dict[str, Any]) -> dict[str, Any]:
    return _profile_view(client.patch("/api/v1/users/me", payload))


def _profile_view(p: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "id", "email", "display_name", "first_name", "last_name", "name_pronunciation",
        "phone", "phone_country_code", "phone_label", "zmail", "location", "company",
        "department", "job_title", "manager", "language", "time_zone", "date_format",
        "time_format", "pmi", "pmi_passcode", "pmi_use_for_instant", "host_key",
        "sign_in_email", "plan_type", "plan_label", "account_no", "pmi_invite_link",
        "avatar_url",
    )
    return {key: p.get(key) for key in keys}


def _dial_code(value: str) -> str:
    """'+44', '44', 'GB' or 'United Kingdom' -> the dial code the country picker stores."""
    entries: list[dict[str, str]] = ui_constants()["phone_country_codes"]
    text = value.strip()
    if re.fullmatch(r"\+?\d{1,4}", text):
        code = "+" + text.lstrip("+")
        if any(e["code"] == code for e in entries):
            return code
    else:
        for e in entries:
            if e["iso"].lower() == text.lower() or e["name"].lower() == text.lower():
                return e["code"]
    raise fail(
        f"country_code {value!r} is not in the Country/Region list. Use a dial code such as "
        "'+1' or '+44', an ISO code such as 'GB', or a name from "
        "list_field_options('phone_country_codes')."
    )


def register_profile_tools(mcp: FastMCP) -> None:
    """Register profile tools."""

    @mcp.tool(
        name="get_my_profile",
        description=(
            "Get the signed-in user's profile: id, email, display name, first/last name, phone "
            "(number, country code, label), zmail, location, company, department, job title, "
            "manager, time zone, date format, time format, Personal Meeting ID (pmi) and whether "
            "it is used for instant meetings, host key, account number and avatar_url (the "
            "uploaded picture; null means the app shows initials)."
        ),
        structured_output=True,
        annotations=ro("Get My Profile"),
    )
    async def get_my_profile() -> dict[str, Any]:
        return await run(lambda: _profile_view(_me()))

    @mcp.tool(
        name="update_profile",
        description=(
            "Edit your personal information (the profile card's Edit form): first_name, "
            "last_name, display_name, name_pronunciation, location, company, department, "
            "job_title, manager. Pass only the fields to change; the others are saved back as "
            "they are. Values are trimmed. display_name is required and cannot be emptied; the "
            "other fields may be cleared with ''."
        ),
        structured_output=True,
        annotations=mutating("Update Profile"),
    )
    async def update_profile(
        first_name: Annotated[str | None, Field(description="First name.")] = None,
        last_name: Annotated[str | None, Field(description="Last name.")] = None,
        display_name: Annotated[str | None, Field(description="Display name (required, non-empty).")] = None,
        name_pronunciation: Annotated[str | None, Field(description="Name pronunciation.")] = None,
        location: Annotated[str | None, Field(description="Location.")] = None,
        company: Annotated[str | None, Field(description="Company.")] = None,
        department: Annotated[str | None, Field(description="Department.")] = None,
        job_title: Annotated[str | None, Field(description="Job title.")] = None,
        manager: Annotated[str | None, Field(description="Manager.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            changes = {
                "first_name": first_name, "last_name": last_name, "display_name": display_name,
                "name_pronunciation": name_pronunciation, "location": location,
                "company": company, "department": department, "job_title": job_title,
                "manager": manager,
            }
            if all(value is None for value in changes.values()):
                raise fail("Nothing to change: pass at least one profile field.")
            current = _me()
            payload: dict[str, Any] = {}
            for key in _PROFILE_FIELDS:
                value = changes[key] if changes[key] is not None else (current.get(key) or "")
                text = str(value).strip()
                if len(text) > 255:
                    raise fail(f"{key} is too long (maximum 255 characters).")
                payload[key] = text
            if not payload["display_name"]:
                raise fail("display_name is required and cannot be empty.")
            return _save(payload)

        return await run(_run)

    @mcp.tool(
        name="update_phone_number",
        description=(
            "Add or change your profile phone number (the Phone dialog). phone accepts digits, "
            "spaces, hyphens and parentheses and must contain 4-15 digits. country_code is the "
            "dial code ('+1', '+44', …), an ISO country code or a country name from the "
            "Country/Region list. label is 'Mobile', 'Work', 'Home' or 'Other'. Omitted "
            "arguments keep the current value; a phone number and a country code must be set in "
            "the end."
        ),
        structured_output=True,
        annotations=mutating("Update Phone Number"),
    )
    async def update_phone_number(
        phone: Annotated[str | None, Field(description="Phone number, e.g. '(512) 555-0199'.")] = None,
        country_code: Annotated[str | None, Field(description="Dial code, ISO code or country name.")] = None,
        label: Annotated[PhoneLabel | None, Field(description="'Mobile', 'Work', 'Home' or 'Other'.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if phone is None and country_code is None and label is None:
                raise fail("Nothing to change: pass phone, country_code and/or label.")
            current = _me()
            number = (phone if phone is not None else (current.get("phone") or "")).strip()
            if not number:
                raise fail("phone is required: there is no phone number on the profile yet.")
            if not re.fullmatch(r"[\d\s\-()]+", number):
                raise fail(
                    "phone is not valid: only digits, spaces, hyphens and parentheses are allowed."
                )
            digits = re.sub(r"\D", "", number)
            if not 4 <= len(digits) <= 15:
                raise fail(f"phone is not valid: it has {len(digits)} digits, 4-15 are required.")
            raw_code = country_code if country_code is not None else (current.get("phone_country_code") or "")
            if not raw_code.strip():
                raise fail("country_code is required: no Country/Region is selected yet.")
            new_label = label if label is not None else (current.get("phone_label") or None)
            return _save(
                {"phone": number, "phone_country_code": _dial_code(raw_code), "phone_label": new_label}
            )

        return await run(_run)

    @mcp.tool(
        name="update_zmail_address",
        description=(
            "Create or change your Zoom Mail (Zmail) address. Pass the part before the @: the "
            "app appends '@zmail.com' (a full 'name@zmail.com' is accepted too). Allowed "
            "characters: letters, numbers, periods, underscores, equals signs and hyphens; it "
            "cannot be empty."
        ),
        structured_output=True,
        annotations=mutating("Update Zmail Address"),
    )
    async def update_zmail_address(
        prefix: Annotated[str, Field(description="Mailbox name, e.g. 'dana.prewitt'.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            text = prefix.strip()
            if text.lower().endswith(_ZMAIL_DOMAIN):
                text = text[: -len(_ZMAIL_DOMAIN)]
            if not text:
                raise fail("prefix is required: the Zmail name cannot be empty.")
            if not re.fullmatch(r"[A-Za-z0-9._=-]+", text):
                raise fail(
                    f"prefix {prefix!r} is not valid: only letters, numbers, periods, "
                    "underscores, equals signs and hyphens are allowed."
                )
            return _save({"zmail": f"{text}{_ZMAIL_DOMAIN}"})

        return await run(_run)

    @mcp.tool(
        name="update_time_zone",
        description=(
            "Change your profile time zone. time_zone must be one of the profile dropdown's "
            "entries, given as its id (e.g. 'America/New_York') or its label (e.g. '(GMT-5:00) "
            "Eastern Time (US and Canada)'); see list_field_options('profile_time_zones'). The "
            "id is what gets stored."
        ),
        structured_output=True,
        annotations=mutating("Update Time Zone"),
    )
    async def update_time_zone(
        time_zone: Annotated[str, Field(description="Time zone id or dropdown label.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            entries: list[dict[str, str]] = ui_constants()["profile_time_zones"]
            text = time_zone.strip().lower()
            exact = [e for e in entries if e["value"].lower() == text or e["label"].lower() == text]
            if not exact:
                name = re.sub(r"^\(gmt[^)]*\)\s*", "", text)
                exact = [e for e in entries if re.sub(r"^\(gmt[^)]*\)\s*", "", e["label"].lower()) == name]
            if len(exact) != 1:
                near = [e["value"] for e in entries if text and text in (e["value"] + " " + e["label"]).lower()][:8]
                raise fail(
                    f"time_zone {time_zone!r} is not in the profile Time Zone dropdown. "
                    f"Candidates: {', '.join(near) or 'see list_field_options(profile_time_zones)'}."
                )
            return _save({"time_zone": exact[0]["value"]})

        return await run(_run)

    @mcp.tool(
        name="update_date_format",
        description=(
            "Change your preferred date format. date_format must be exactly one of: mm/dd/yyyy, "
            "mm/dd/yy, m/d/yyyy, yyyy-mm-dd, yy-mm-dd, yyyy/mm/dd, yy/mm/dd, yyyy/m/d, yy/m/d, "
            "yyyy.mm.dd, yy.mm.dd, dd/mm/yyyy, dd/mm/yy, dd.mm.yyyy, dd.mm.yy, d.m.yy, "
            "dd-mm-yyyy, yyyy/dd/mm."
        ),
        structured_output=True,
        annotations=mutating("Update Date Format"),
    )
    async def update_date_format(
        date_format: Annotated[str, Field(description="One of the listed formats, e.g. 'dd/mm/yyyy'.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            allowed: list[str] = ui_constants()["date_formats"]
            text = date_format.strip().lower()
            if text not in allowed:
                raise fail(
                    f"date_format {date_format!r} is not offered. Allowed: {', '.join(allowed)}."
                )
            return _save({"date_format": text})

        return await run(_run)

    @mcp.tool(
        name="update_time_format",
        description=(
            "Change your preferred time format: '24h' ('Use 24-hour time' ticked) or '12h'."
        ),
        structured_output=True,
        annotations=mutating("Update Time Format"),
    )
    async def update_time_format(
        time_format: Annotated[Literal["12h", "24h"], Field(description="'12h' or '24h'.")],
    ) -> dict[str, Any]:
        return await run(lambda: _save({"time_format": time_format}))

    @mcp.tool(
        name="update_host_key",
        description=(
            "Change your host key, the 6-digit number used to claim host in meetings. host_key "
            "must be exactly 6 digits (digits only)."
        ),
        structured_output=True,
        annotations=mutating("Update Host Key"),
    )
    async def update_host_key(
        host_key: Annotated[str, Field(description="Exactly 6 digits, e.g. '482913'.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            text = host_key.strip()
            if not re.fullmatch(r"\d{6}", text):
                raise fail(
                    f"host_key {host_key!r} is not valid: it must be exactly 6 digits, nothing else."
                )
            return _save({"host_key": text})

        return await run(_run)

    @mcp.tool(
        name="update_pmi_settings",
        description=(
            "Change your Personal Meeting ID (PMI) and/or whether instant meetings use it. pmi "
            "must have 10 or 11 digits (spaces and hyphens are ignored). use_for_instant_meetings "
            "is the 'Use Personal Meeting ID for instant meetings' checkbox. Omitted arguments "
            "keep the current value."
        ),
        structured_output=True,
        annotations=mutating("Update PMI Settings"),
    )
    async def update_pmi_settings(
        pmi: Annotated[str | None, Field(description="New Personal Meeting ID, 10-11 digits.")] = None,
        use_for_instant_meetings: Annotated[bool | None, Field(description="Use the PMI for instant meetings.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if pmi is None and use_for_instant_meetings is None:
                raise fail("Nothing to change: pass pmi and/or use_for_instant_meetings.")
            current = _me()
            raw = pmi if pmi is not None else str(current.get("pmi") or "")
            if pmi is not None and not re.fullmatch(r"[\d\s\-]+", pmi.strip()):
                raise fail(f"pmi {pmi!r} is not valid: it must consist of digits only.")
            digits = re.sub(r"\D", "", raw)
            if not 10 <= len(digits) <= 11:
                raise fail(
                    f"pmi is not valid: it has {len(digits)} digits, a Personal Meeting ID has 10 or 11."
                )
            flag = (
                use_for_instant_meetings
                if use_for_instant_meetings is not None
                else bool(current.get("pmi_use_for_instant"))
            )
            return _save({"pmi": digits, "pmi_use_for_instant": flag})

        return await run(_run)
