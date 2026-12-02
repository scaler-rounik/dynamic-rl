"""Settings tools: the Settings dialog's General and Mail pages, and the search box's recent searches.

Saving a Mail page sends ``PATCH /api/settings/mail`` with the whole section the page edits
(``compose`` / ``junk`` / ``message_handling`` / ``general``) as the dialog's Save does; the
General pages send ``PATCH /api/settings`` with the changed fields only.
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, constants
from outlook_mcp.tools._common import additive, mutating, read_only

Section = Literal[
    "all", "language_and_time", "search", "compose_and_reply", "junk_email", "message_handling",
    "customize_actions", "smart_suggestions",
]
_MAIL_SECTION = {
    "compose_and_reply": "compose", "junk_email": "junk", "message_handling": "message_handling",
    "customize_actions": "general", "smart_suggestions": "general",
}


def _general_view(user: dict[str, Any], section: str) -> dict[str, Any]:
    if section == "language_and_time":
        return {k: user.get(k) for k in ("language", "date_format", "time_format")}
    return {
        "search_scope": user.get("search_scope"),
        "search_scope_label": constants.SEARCH_SCOPES.get(int(user.get("search_scope") or 0)),
        "include_deleted_items": user.get("include_deleted_items"),
        "show_top_results": user.get("show_top_results"),
    }


def _mail_view(mail: dict[str, Any], section: str) -> dict[str, Any]:
    block = dict(mail.get(_MAIL_SECTION[section]) or {})
    if section == "customize_actions":
        qa = block.get("quick_actions") or {}
        return {
            "quick_actions": {key: bool(qa.get(api)) for key, api in constants.QUICK_ACTIONS.items()},
            "swipe_right": block.get("swipe_right"), "swipe_left": block.get("swipe_left"),
        }
    if section == "smart_suggestions":
        return {"show_suggested_replies": block.get("show_suggested_replies")}
    return block


def _pick(value: str, options: list[tuple[str, str]], argument: str) -> str:
    text = value.strip()
    for code, label in options:
        if text.lower() in (code.lower(), label.lower()):
            return code
    raise ToolError(f"Argument '{argument}': '{value}' is not offered. Choose one of: "
                    + ", ".join(f"{code} ({label})" for code, label in options) + ".")


def _one_of(value: str, options: list[str], argument: str) -> str:
    for option in options:
        if value.strip().lower() == option.lower():
            return option
    raise ToolError(f"Argument '{argument}': '{value}' is not offered. Choose one of: {', '.join(options)}.")


def _junk_entry(value: str, argument: str) -> str:
    entry = value.strip()
    if not (constants.EMAIL_RE.match(entry) or constants.DOMAIN_RE.match(entry)):
        raise ToolError(f"Argument '{argument}': '{value}' - Error - Either the email address or domain name isn't formatted correctly.")
    return entry


def _save_mail(section: str, changes: dict[str, Any]) -> dict[str, Any]:
    """The Mail page's Save: the whole section as the dialog holds it, with the changes applied."""
    current = client.get("/api/settings/mail") or {}
    block = dict(current.get(section) or {})
    before = dict(block)
    block.update(changes)
    if block == before:
        return {"changed": False, "settings": before}
    saved = client.patch("/api/settings/mail", {section: block})
    return {"changed": True, "settings": (saved or {}).get(section)}


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get Settings"))
    def get_settings(section: Section) -> dict[str, Any]:
        """Open a page of the Settings dialog and read its current values.

        section: language_and_time (General > Language and time), search (General > Search),
        compose_and_reply, junk_email (incl. safe / blocked senders lists), message_handling,
        customize_actions (quick actions, swipe actions), smart_suggestions (Mail pages), or all.
        """
        out: dict[str, Any] = {}
        wanted = list(_MAIL_SECTION) + ["language_and_time", "search"] if section == "all" else [section]
        user = client.get("/api/settings") if any(s in ("language_and_time", "search") for s in wanted) else None
        mail = client.get("/api/settings/mail") if any(s in _MAIL_SECTION for s in wanted) else None
        for name in wanted:
            out[name] = _general_view(user or {}, name) if name in ("language_and_time", "search") else _mail_view(mail or {}, name)
        return out

    @mcp.tool(annotations=read_only("List Setting Options"))
    def list_setting_options(section: Section = "all") -> dict[str, Any]:
        """The choices each Settings page offers (languages, date / time formats, fonts and sizes,
        paste options, junk levels, mark-as-read and read-receipt options, swipe actions ...)."""
        options: dict[str, Any] = {
            "language_and_time": {
                "language": [{"value": c, "label": l} for c, l in constants.LANGUAGES],
                "date_format": [{"value": c, "example": l} for c, l in constants.DATE_FORMATS],
                "time_format": [{"value": c, "example": l} for c, l in constants.TIME_FORMATS],
            },
            "search": {"search_scope": [{"value": k, "label": v} for k, v in constants.SEARCH_SCOPES.items()],
                       "toggles": ["include_deleted_items", "show_top_results"]},
            "compose_and_reply": {
                "font": constants.FONTS, "font_size": constants.FONT_SIZES,
                "font_color": [{"name": n, "hex": h} for n, h in constants.FONT_COLORS],
                "paste_from_emails": constants.PASTE_OPTIONS, "paste_from_other_apps": constants.PASTE_OPTIONS,
                "reply_option": list(constants.REPLY_OPTIONS.values()), "undo_send_seconds": constants.UNDO_SEND_SECONDS,
                "toggles": {"always_show_bcc": "Always show Bcc", "bold / italic / underline": "default text style",
                            **constants.COMPOSE_TOGGLES},
            },
            "junk_email": {"junk_handling": constants.JUNK_LEVELS, "toggles": constants.JUNK_TOGGLES,
                           "lists": constants.JUNK_LISTS,
                           "list_entry": "an email address (name@domain.com) or a domain (domain.com)"},
            "message_handling": {
                "mark_as_read_option": constants.MARK_AS_READ_OPTIONS, "mark_as_read_delay": "1-30 seconds",
                "read_receipt_option": constants.READ_RECEIPT_OPTIONS,
                "translation_option": constants.TRANSLATION_OPTIONS, "toggles": constants.MESSAGE_HANDLING_TOGGLES,
            },
            "customize_actions": {"quick_actions": constants.QUICK_ACTION_LABELS, "swipe_actions": constants.SWIPE_ACTIONS},
            "smart_suggestions": {"toggles": {"show_suggested_replies": "Show suggested replies"}},
        }
        return options if section == "all" else {section: options[section]}

    @mcp.tool(annotations=mutating("Update Language And Time"))
    def update_language_and_time(
        language: str | None = None, date_format: str | None = None, time_format: str | None = None
    ) -> dict[str, Any]:
        """General > Language and time: language (e.g. 'en-GB' or 'English (United Kingdom)'),
        date format (e.g. 'dd-MMM-yy') and time format (e.g. 'h:mm tt'), then Save."""
        changes: dict[str, Any] = {}
        if language is not None:
            changes["language"] = _pick(language, constants.LANGUAGES, "language")
        if date_format is not None:
            changes["date_format"] = _pick(date_format, constants.DATE_FORMATS, "date_format")
        if time_format is not None:
            changes["time_format"] = _pick(time_format, constants.TIME_FORMATS, "time_format")
        return _save_general(changes)

    def _save_general(changes: dict[str, Any]) -> dict[str, Any]:
        if not changes:
            raise ToolError("Nothing to change: give at least one setting.")
        current = client.get("/api/settings") or {}
        diff = {k: v for k, v in changes.items() if current.get(k) != v}
        if not diff:
            return {"changed": False, "settings": current}
        saved = client.patch("/api/settings", diff)
        return {"changed": True, "changed_fields": sorted(diff), "settings": saved}

    @mcp.tool(annotations=mutating("Update Search Settings"))
    def update_search_settings(
        search_scope: Literal[0, 1, 2] | None = None,
        include_deleted_items: bool | None = None,
        show_top_results: bool | None = None,
    ) -> dict[str, Any]:
        """General > Search, then Save.

        search_scope: 0 = All folders when searching from the inbox, 1 = All folders, 2 = Current folder.
        include_deleted_items: include results from Deleted Items. show_top_results: show Top results.
        """
        changes: dict[str, Any] = {}
        if search_scope is not None:
            changes["search_scope"] = int(search_scope)
        if include_deleted_items is not None:
            changes["include_deleted_items"] = include_deleted_items
        if show_top_results is not None:
            changes["show_top_results"] = show_top_results
        return _save_general(changes)

    @mcp.tool(annotations=mutating("Update Compose Settings"))
    def update_compose_settings(
        always_show_bcc: bool | None = None,
        font: str | None = None,
        font_size: str | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        underline: bool | None = None,
        font_color: str | None = None,
        paste_from_emails: str | None = None,
        paste_from_other_apps: str | None = None,
        reply_option: Literal["Reply", "ReplyAll"] | None = None,
        undo_send_seconds: int | None = None,
        preview_links_in_email: bool | None = None,
        use_commas_as_separators: bool | None = None,
        show_joyful_animations: bool | None = None,
        edge_autofill_enabled: bool | None = None,
    ) -> dict[str, Any]:
        """Mail > Compose and reply, then Save. Only the settings you give change.

        Args:
            always_show_bcc: always show the Bcc line.
            font, font_size, bold, italic, underline, font_color: the default message format
                (fonts and sizes as list_setting_options lists them; sizes 8-72 as text, e.g. '12').
            paste_from_emails, paste_from_other_apps: Keep source formatting, Merge formatting or Keep text only.
            reply_option: Reply or ReplyAll (the default reply button).
            undo_send_seconds: 0, 5, 10, 15, 20, 25 or 30.
            preview_links_in_email, use_commas_as_separators, show_joyful_animations,
                edge_autofill_enabled: the page's switches.
        """
        changes: dict[str, Any] = {}
        for key, value in (("always_show_bcc", always_show_bcc), ("is_bold", bold), ("is_italic", italic),
                           ("is_underline", underline), ("preview_links_in_email", preview_links_in_email),
                           ("use_commas_as_separators", use_commas_as_separators),
                           ("show_joyful_animations", show_joyful_animations),
                           ("edge_autofill_enabled", edge_autofill_enabled)):
            if value is not None:
                changes[key] = value
        if font is not None:
            changes["selected_font"] = _one_of(font, constants.FONTS, "font")
        if font_size is not None:
            changes["selected_font_size"] = _one_of(str(font_size).removesuffix("pt").strip(), constants.FONT_SIZES, "font_size")
        if font_color is not None:
            changes["font_color"] = _pick(font_color, [(h, n) for n, h in constants.FONT_COLORS], "font_color")
        if paste_from_emails is not None:
            changes["paste_from_emails"] = _one_of(paste_from_emails, constants.PASTE_OPTIONS, "paste_from_emails")
        if paste_from_other_apps is not None:
            changes["paste_from_other_apps"] = _one_of(paste_from_other_apps, constants.PASTE_OPTIONS, "paste_from_other_apps")
        if reply_option is not None:
            changes["reply_option"] = reply_option
        if undo_send_seconds is not None:
            if undo_send_seconds not in constants.UNDO_SEND_SECONDS:
                raise ToolError("Argument 'undo_send_seconds' must be 0, 5, 10, 15, 20, 25 or 30 (the slider's steps).")
            changes["undo_send_seconds"] = undo_send_seconds
        if not changes:
            raise ToolError("Nothing to change: give at least one setting.")
        return _save_mail("compose", changes)

    @mcp.tool(annotations=mutating("Update Junk Email Settings"))
    def update_junk_settings(
        junk_handling: Literal["Standard", "Strict"] | None = None,
        block_attachments: bool | None = None,
        trust_contacts: bool | None = None,
        add_safe_senders: list[str] | None = None,
        remove_safe_senders: list[str] | None = None,
        add_blocked_senders: list[str] | None = None,
        remove_blocked_senders: list[str] | None = None,
        add_safe_mailing_lists: list[str] | None = None,
        remove_safe_mailing_lists: list[str] | None = None,
    ) -> dict[str, Any]:
        """Mail > Junk email, then Save.

        Args:
            junk_handling: Standard or Strict filtering.
            block_attachments: block attachments, pictures and links from anyone not in Safe senders.
            trust_contacts: trust email from my contacts.
            add_* / remove_*: entries of the Safe senders and domains, Blocked senders and domains
                and Safe mailing lists (each an email address or a domain such as example.com).
        """
        current = (client.get("/api/settings/mail") or {}).get("junk") or {}
        changes: dict[str, Any] = {}
        if junk_handling is not None:
            changes["junk_handling"] = junk_handling
        if block_attachments is not None:
            changes["block_attachments"] = block_attachments
        if trust_contacts is not None:
            changes["trust_contacts"] = trust_contacts
        for field, add, remove in (("safe_senders", add_safe_senders, remove_safe_senders),
                                   ("blocked_senders", add_blocked_senders, remove_blocked_senders),
                                   ("safe_mailing_lists", add_safe_mailing_lists, remove_safe_mailing_lists)):
            if add is None and remove is None:
                continue
            entries = list(current.get(field) or [])
            for raw in add or []:
                entry = _junk_entry(raw, f"add_{field}")
                if entry.lower() not in (e.lower() for e in entries):
                    entries.append(entry)
            for raw in remove or []:
                lowered = raw.strip().lower()
                if lowered not in (e.lower() for e in entries):
                    raise ToolError(f"'{raw}' is not in the {constants.JUNK_LISTS[field]} list.")
                entries = [e for e in entries if e.lower() != lowered]
            changes[field] = entries
        if not changes:
            raise ToolError("Nothing to change: give at least one setting.")
        return _save_mail("junk", changes)

    @mcp.tool(annotations=mutating("Update Message Handling Settings"))
    def update_message_handling_settings(
        empty_deleted_items: bool | None = None,
        mark_as_read_option: Literal["Instant", "Delayed", "OnSelectionChange", "Never"] | None = None,
        mark_as_read_delay: int | None = None,
        keep_unread_in_filter: bool | None = None,
        read_receipt_option: Literal["DoNotAutomaticallySend", "AlwaysSend", "NeverSend"] | None = None,
        show_shopping_links: bool | None = None,
        confirm_actions: bool | None = None,
        translation_option: Literal["Automatic", "Suggest", "Never"] | None = None,
    ) -> dict[str, Any]:
        """Mail > Message handling, then Save.

        Args:
            empty_deleted_items: empty my Deleted Items folder when I sign out.
            mark_as_read_option: Instant (as soon as selected), Delayed (after mark_as_read_delay
                seconds, 1-30), OnSelectionChange (when the selection changes), Never.
            keep_unread_in_filter: keep items that are filtered as unread when I move away from them.
            read_receipt_option: DoNotAutomaticallySend (ask me), AlwaysSend, NeverSend.
            show_shopping_links, confirm_actions (ask before deleting or archiving): switches.
            translation_option: Automatic, Suggest or Never.
        """
        changes: dict[str, Any] = {}
        for key, value in (("empty_deleted_items", empty_deleted_items), ("mark_as_read_option", mark_as_read_option),
                           ("keep_unread_in_filter", keep_unread_in_filter), ("read_receipt_option", read_receipt_option),
                           ("show_shopping_links", show_shopping_links), ("confirm_actions", confirm_actions),
                           ("translation_option", translation_option)):
            if value is not None:
                changes[key] = value
        if mark_as_read_delay is not None:
            if not 1 <= mark_as_read_delay <= 30:
                raise ToolError("Argument 'mark_as_read_delay' must be between 1 and 30 seconds.")
            changes["mark_as_read_delay"] = mark_as_read_delay
        if not changes:
            raise ToolError("Nothing to change: give at least one setting.")
        return _save_mail("message_handling", changes)

    @mcp.tool(annotations=mutating("Update Customize Actions"))
    def update_customize_actions(
        move_to_folder: bool | None = None,
        mark_read_unread: bool | None = None,
        flag: bool | None = None,
        pin: bool | None = None,
        archive: bool | None = None,
        delete: bool | None = None,
        swipe_right: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"] | None = None,
        swipe_left: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"] | None = None,
    ) -> dict[str, Any]:
        """Mail > Customize actions, then Save: which quick actions show when you hover over a
        message (move_to_folder, mark_read_unread, flag, pin, archive, delete: on / off), and the
        swipe right / swipe left actions."""
        current = (client.get("/api/settings/mail") or {}).get("general") or {}
        changes: dict[str, Any] = {}
        toggles = {"move_to_folder": move_to_folder, "mark_read_unread": mark_read_unread, "flag": flag, "pin": pin,
                   "archive": archive, "delete": delete}
        if any(v is not None for v in toggles.values()):
            quick = dict(current.get("quick_actions") or {})
            for key, value in toggles.items():
                if value is not None:
                    quick[constants.QUICK_ACTIONS[key]] = value
            changes["quick_actions"] = quick
        if swipe_right is not None:
            changes["swipe_right"] = swipe_right
        if swipe_left is not None:
            changes["swipe_left"] = swipe_left
        if not changes:
            raise ToolError("Nothing to change: give at least one setting.")
        return _save_mail("general", changes)

    @mcp.tool(annotations=mutating("Update Smart Suggestions"))
    def update_smart_suggestions(show_suggested_replies: bool) -> dict[str, Any]:
        """Mail > Smart suggestions, then Save: show suggested replies on or off."""
        return _save_mail("general", {"show_suggested_replies": show_suggested_replies})

    @mcp.tool(annotations=additive("Save Recent Search"))
    def save_recent_search(query: str) -> dict[str, Any]:
        """Put a query in the search box's recent searches, as pressing Enter in the search box (or
        opening one of its results) does. A query already there moves to the top; the app keeps
        the last 20."""
        text = (query or "").strip()
        if not text:
            raise ToolError("The search query is empty.")
        saved = client.post("/api/search/recent", {"query": text})
        return {"saved": True, "search_id": saved.get("id"), "query": saved.get("query"),
                "searched_at": saved.get("searched_at")}
