"""The Schedule / Edit Meeting form, reproduced as data.

``frontend/components/ScheduleMeetingForm`` keeps the whole form in React state and sends ONE
full body to ``POST /api/v1/meetings`` or ``PATCH /api/v1/meetings/{id}``. To write what the UI
writes, the tools build that same body: start from the form's initial state (create) or from
the stored meeting (edit), overlay the fields the caller changed, then apply the form's own
save-time rules (security option required, non-zero duration, interpreter rows filtered, …).
"""

from __future__ import annotations

import re
from datetime import date as date_cls
from typing import Any, Literal

from pydantic import BaseModel, Field

from zoom_mcp import client
from zoom_mcp.superset_tools._common import fail, ui_constants

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_PALETTE = [
    "#007c7c", "#b36200", "#1a73e8", "#c41d4d", "#5e4fa2",
    "#2d8a3e", "#d97706", "#6d28d9", "#0891b2", "#be185d",
]
# When "Personal Meeting ID" is chosen the form posts the signed-in user's own PMI
# (``profile.pmi`` from GET /api/v1/users/me, ScheduleMeetingForm.tsx); with no PMI on the
# profile it posts the generated-id body unchanged.
DEFAULT_TIME_ZONE = "(GMT-08:00) Pacific Time (US and Canada)"
DEFAULT_PASSCODE = "K9mZg7"


class LanguageInterpreter(BaseModel):
    """One language-interpretation row: an interpreter and the language pair they cover."""

    email: str = Field(description="Interpreter's email address.")
    language_a: str = Field(description="First language, e.g. 'English'.")
    language_b: str = Field(description="Second language, e.g. 'Spanish'.")


class SignLanguageInterpreter(BaseModel):
    """One sign-language interpretation row."""

    email: str = Field(description="Interpreter's email address.")
    language: str = Field(description="Sign language, e.g. 'American Sign Language'.")


class Recurrence(BaseModel):
    """Recurrence rule of a recurring meeting."""

    type: Literal["Daily", "Weekly", "Monthly", "No Fixed Time"] = "Daily"
    interval: int = Field(default=1, ge=1, le=99, description="Repeat every N days/weeks/months.")
    end_type: Literal["noEnd", "byDate", "afterCount"] = "afterCount"
    end_date: str | None = Field(default=None, description="End date (YYYY-MM-DD) for byDate.")
    end_after: int | None = Field(default=None, ge=1, le=60, description="Occurrences for afterCount.")


def default_form(today_mdy: str) -> dict[str, Any]:
    """Initial state of the Schedule Meeting form (create mode)."""
    return {
        "topic": "My Meeting",
        "description": "",
        "date": today_mdy,
        "time": "6:00",
        "ampm": "AM",
        "durationMinutes": 60,
        "timeZone": DEFAULT_TIME_ZONE,
        "passcode": DEFAULT_PASSCODE,
        "waitingRoom": False,
        "invitees": [],
        "hostVideo": "on",
        "participantVideo": "on",
        "allowNotes": True,
        "continuousChat": True,
        "recurring": False,
        "recurrence": None,
        "audioOption": "both",
        "encryption": "enhanced",
        "enableLanguageInterpretation": False,
        "signLanguageInterpretation": False,
        "languageInterpreters": [],
        "signLanguageChannels": [],
        "joinBeforeHost": True,
        "muteUponEntry": False,
        "autoRecording": False,
        "autoRecordingTarget": "local",
        "regionBlock": False,
        "regionBlockMode": "block",
        "regionBlockCountries": [],
        "alternativeHosts": "",
        "registrationRequired": False,
    }


def form_from_meeting(existing: dict[str, Any]) -> dict[str, Any]:
    """Edit mode: the form is seeded from GET /api/v1/meetings/{id} (same keys as the body)."""
    form = default_form(existing.get("date") or "")
    for key in form:
        if key in existing and existing[key] is not None:
            form[key] = existing[key]
    form["description"] = existing.get("description") or ""
    form["passcode"] = existing.get("passcode") or ""
    form["recurrence"] = existing.get("recurrence")
    return form


# ── value parsing ────────────────────────────────────────────────────────────
def parse_date(value: str, arg: str = "date") -> str:
    """'YYYY-MM-DD' or 'MM/DD/YYYY' -> the form's canonical 'MM/DD/YYYY'."""
    text = value.strip()
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if match:
        year, month, day = (int(g) for g in match.groups())
    else:
        match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
        if not match:
            raise fail(f"{arg} {value!r} is not a date. Use YYYY-MM-DD (or MM/DD/YYYY).")
        month, day, year = (int(g) for g in match.groups())
    try:
        date_cls(year, month, day)
    except ValueError as exc:
        raise fail(f"{arg} {value!r} is not a real calendar date.") from exc
    return f"{month:02d}/{day:02d}/{year:04d}"


def parse_time(value: str) -> tuple[str, str]:
    """'14:30', '2:30 PM' or '2 PM' -> ('2:30', 'PM'). Minutes must be a multiple of 5."""
    text = value.strip().upper().replace(".", "")
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?", text)
    if not match:
        raise fail(f"time {value!r} is not valid. Use 24-hour 'HH:MM' or 12-hour 'h:mm AM/PM'.")
    hour, minute, suffix = int(match.group(1)), int(match.group(2) or 0), match.group(3)
    if minute > 59:
        raise fail(f"time {value!r} is not valid: minutes must be 00-59.")
    if suffix:
        if not 1 <= hour <= 12:
            raise fail(f"time {value!r} is not valid: with AM/PM the hour must be 1-12.")
        hour12, ampm = hour, suffix
    else:
        if hour > 23:
            raise fail(f"time {value!r} is not valid: the hour must be 0-23.")
        ampm = "PM" if hour >= 12 else "AM"
        hour12 = hour % 12 or 12
    if minute % 5 != 0:
        raise fail(
            f"time {value!r} is not selectable: the time dropdown offers 5-minute steps only "
            "(:00, :05, … :55)."
        )
    return f"{hour12}:{minute:02d}", ampm


def _strip_gmt(label: str) -> str:
    return re.sub(r"^\(GMT[^)]*\)\s*", "", label).strip().lower()


def resolve_time_zone(value: str) -> str:
    """Map a caller's time zone to one label of the form's dropdown (lib/timezones.ts).

    Accepts the exact label, the label without its '(GMT±hh:mm)' prefix, an IANA id that the
    profile list maps to the same name (e.g. 'America/Chicago'), or an unambiguous substring.
    """
    options: list[str] = ui_constants()["meeting_time_zones"]
    text = value.strip()
    if text in options:
        return text
    lowered = text.lower()
    for opt in options:
        if opt.lower() == lowered:
            return opt
    by_name = [opt for opt in options if _strip_gmt(opt) == _strip_gmt(text)]
    if len(by_name) == 1:
        return by_name[0]
    for entry in ui_constants()["profile_time_zones"]:
        if entry["value"].lower() == lowered:
            name = _strip_gmt(entry["label"])
            hits = [opt for opt in options if _strip_gmt(opt) == name]
            if len(hits) == 1:
                return hits[0]
    partial = [opt for opt in options if lowered in opt.lower()]
    if len(partial) == 1:
        return partial[0]
    hint = "; ".join(partial[:8]) if partial else "see list_field_options('meeting_time_zones')"
    raise fail(
        f"time_zone {value!r} does not match exactly one entry of the Time Zone dropdown. "
        f"Use a label such as '(GMT-06:00) Central Time (US and Canada)'. Candidates: {hint}"
    )


def _hash_color(text: str) -> str:
    """InviteesField.hashColor: sum of UTF-16 code units modulo the palette size."""
    units = text.encode("utf-16-le")
    total = sum(int.from_bytes(units[i : i + 2], "little") for i in range(0, len(units), 2))
    return _PALETTE[total % len(_PALETTE)]


def _search_directory(query: str, limit: int = 20) -> list[dict[str, Any]]:
    return client.get("/api/v1/employees", params={"q": query, "limit": limit}) or []


def resolve_invitees(entries: list[str]) -> list[dict[str, str]]:
    """Emails / directory names -> the InviteeRef objects the invitee picker would add."""
    refs: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in entries:
        text = raw.strip()
        if not text:
            continue
        matches = _search_directory(text) if len(text) >= 3 else []
        exact = [
            e for e in matches
            if e["email"].lower() == text.lower() or e["name"].lower() == text.lower()
        ]
        if len(exact) == 1:
            emp = exact[0]
            ref = {"name": emp["name"], "email": emp["email"], "avatarColor": emp["avatarColor"]}
        elif _EMAIL_RE.match(text):
            ref = {"name": text, "email": text, "avatarColor": _hash_color(text)}
        else:
            names = ", ".join(f"{e['name']} <{e['email']}>" for e in matches[:5]) or "none"
            raise fail(
                f"invitee {raw!r} is neither a valid email address nor exactly one directory "
                f"user (matches: {names}). Pass an email, or use search_users to pick one."
            )
        if ref["email"].lower() in seen:
            continue
        seen.add(ref["email"].lower())
        refs.append(ref)
    return refs


def resolve_alternative_hosts(entries: list[str]) -> str:
    """Directory users -> the comma-separated email string the Alternative Hosts box stores."""
    emails: list[str] = []
    for raw in entries:
        text = raw.strip()
        if not text:
            continue
        matches = _search_directory(text)
        exact = [
            e for e in matches
            if e["email"].lower() == text.lower() or e["name"].lower() == text.lower()
        ]
        if len(exact) != 1:
            names = ", ".join(f"{e['name']} <{e['email']}>" for e in matches[:5]) or "none"
            raise fail(
                f"alternative host {raw!r} must be exactly one user from the directory "
                f"(matches: {names}). Use search_users to find their email."
            )
        if exact[0]["email"] not in emails:
            emails.append(exact[0]["email"])
    return ", ".join(emails)


def resolve_countries(entries: list[str]) -> list[str]:
    """Country names or ISO-3166 alpha-2 codes -> the codes the region dialog stores."""
    by_code = {c["code"]: c for c in ui_constants()["region_countries"]}
    by_name = {c["name"].lower(): c["code"] for c in ui_constants()["region_countries"]}
    codes: list[str] = []
    for raw in entries:
        text = raw.strip()
        code = text.upper() if text.upper() in by_code else by_name.get(text.lower())
        if code is None:
            raise fail(
                f"region_block_countries entry {raw!r} is not a known country. Use an ISO "
                "alpha-2 code such as 'US' or a name from list_field_options('region_countries')."
            )
        if code not in codes:
            codes.append(code)
    return codes


def _check_email(value: str, arg: str) -> str:
    text = value.strip()
    if not _EMAIL_RE.match(text):
        raise fail(f"{arg} {value!r} is not a valid email address.")
    return text


def language_rows(rows: list[LanguageInterpreter]) -> list[dict[str, str]]:
    allowed: list[str] = ui_constants()["interpretation_languages"]
    out: list[dict[str, str]] = []
    for row in rows:
        for lang in (row.language_a, row.language_b):
            if lang not in allowed:
                raise fail(
                    f"language {lang!r} is not offered for interpretation. "
                    f"Allowed: {', '.join(allowed)}."
                )
        out.append(
            {
                "email": _check_email(row.email, "language interpreter email"),
                "languageA": row.language_a,
                "languageB": row.language_b,
            }
        )
    return out


def sign_rows(rows: list[SignLanguageInterpreter]) -> list[dict[str, str]]:
    allowed: list[str] = ui_constants()["sign_languages"]
    out: list[dict[str, str]] = []
    for row in rows:
        if row.language not in allowed:
            raise fail(
                f"sign language {row.language!r} is not offered. Allowed: {', '.join(allowed)}."
            )
        out.append(
            {
                "email": _check_email(row.email, "sign language interpreter email"),
                "language": row.language,
            }
        )
    return out


def recurrence_body(rule: Recurrence, existing: dict[str, Any] | None) -> dict[str, Any]:
    """Recurrence object as the form builds it; skipped dates of the stored rule are kept."""
    end_date = parse_date(rule.end_date, "recurrence.end_date") if rule.end_date else None
    if rule.end_type == "byDate" and end_date is None:
        raise fail("recurrence.end_date is required when recurrence.end_type is 'byDate'.")
    end_after = rule.end_after if rule.end_after is not None else 7
    return {
        "type": rule.type,
        "interval": rule.interval,
        "endType": rule.end_type,
        "endDate": end_date if rule.end_type == "byDate" else None,
        "endAfter": end_after if rule.end_type == "afterCount" else None,
        "skippedDates": list((existing or {}).get("skippedDates") or []),
    }


def apply_template(form: dict[str, Any], template: dict[str, Any]) -> None:
    """useTemplateSelection: copy a template's saved settings into the form."""
    s = template.get("settings") or {}
    form["topic"] = s.get("topic") or template.get("name") or form["topic"]
    if s.get("description") is not None:
        form["description"] = s["description"]
    if isinstance(s.get("duration_minutes"), int):
        form["durationMinutes"] = s["duration_minutes"]
    if s.get("time_zone"):
        form["timeZone"] = s["time_zone"]
    if s.get("passcode") is not None:
        form["passcode"] = s["passcode"]
    if isinstance(s.get("host_video_on"), bool):
        form["hostVideo"] = "on" if s["host_video_on"] else "off"
    if isinstance(s.get("participant_video_on"), bool):
        form["participantVideo"] = "on" if s["participant_video_on"] else "off"
    if isinstance(s.get("my_notes_share"), bool):
        form["allowNotes"] = s["my_notes_share"]
    if isinstance(s.get("meeting_chat_continuous"), bool):
        form["continuousChat"] = s["meeting_chat_continuous"]
    if s.get("audio_options"):
        form["audioOption"] = s["audio_options"]
    if s.get("encryption"):
        form["encryption"] = s["encryption"]
    if isinstance(s.get("join_before_host"), bool):
        form["joinBeforeHost"] = s["join_before_host"]
    if isinstance(s.get("mute_upon_entry"), bool):
        form["muteUponEntry"] = s["mute_upon_entry"]
    if s.get("auto_recording"):
        form["autoRecording"] = s["auto_recording"] != "none"
        if s["auto_recording"] in ("cloud", "local"):
            form["autoRecordingTarget"] = s["auto_recording"]
    if isinstance(s.get("waiting_room"), bool):
        form["waitingRoom"] = s["waiting_room"]
    if s.get("alternative_hosts") is not None:
        form["alternativeHosts"] = s["alternative_hosts"]
    if isinstance(s.get("registration_required"), bool):
        form["registrationRequired"] = s["registration_required"]


def finalize(form: dict[str, Any], require_authentication: bool) -> dict[str, Any]:
    """handleSave: the checks the form runs before it sends the body, then the body itself."""
    if not clean(form["topic"]):
        raise fail("topic is required and cannot be empty.")
    if not form["passcode"] and not form["waitingRoom"] and not require_authentication:
        raise fail(
            "You must select at least one security option: set a passcode, enable waiting_room, "
            "or pass require_authentication=true. (The form refuses to save otherwise.)"
        )
    duration = int(form["durationMinutes"])
    if duration <= 0:
        raise fail("duration_minutes must be greater than 0 (the form refuses a 0 h 0 min meeting).")
    if duration > 24 * 60:
        raise fail("duration_minutes cannot exceed 1440 (24 hours).")
    body = dict(form)
    if not body["enableLanguageInterpretation"]:
        body["languageInterpreters"] = []
    if not body["signLanguageInterpretation"]:
        body["signLanguageChannels"] = []
    if not body["recurring"]:
        body["recurrence"] = None
    elif body["recurrence"] is None:
        raise fail("recurrence is required when recurring is true.")
    return body


def clean(value: Any) -> str:
    return str(value or "").strip()


def check_duration(minutes: int) -> int:
    """Duration dropdowns: hours 0-24 and minutes in 5-minute steps."""
    if minutes <= 0:
        raise fail("duration_minutes must be greater than 0.")
    if minutes > 24 * 60:
        raise fail("duration_minutes cannot exceed 1440 (24 hours).")
    if minutes % 5 != 0:
        raise fail(
            "duration_minutes must be a multiple of 5: the form's duration is an hours dropdown "
            "(0-24) plus a minutes dropdown in 5-minute steps."
        )
    return minutes
