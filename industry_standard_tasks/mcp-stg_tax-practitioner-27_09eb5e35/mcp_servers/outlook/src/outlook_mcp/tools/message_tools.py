"""Message tools: read state, flag, pin, categories, snooze, move / copy / archive / delete /
restore, junk and phishing reports, ignoring a conversation.

Each tool makes the request the message list's context menu or the ribbon makes for that action
and reads the message back. Where the UI does not offer an action in a folder (Archive in Junk
Email, Pin in Deleted Items, Ignore in Sent Items ...) the tool refuses with the reason.
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, clock, mailbox
from outlook_mcp.mailbox import Folders
from outlook_mcp.tools._common import additive, category_names, mutating

SnoozePreset = Literal["later_today", "tomorrow", "this_weekend", "next_week"]
_FOLDER_LABEL = {"trash": "Deleted Items", "junk": "Junk Email", "sent": "Sent Items", "drafts": "Drafts",
                 "deletions": "the Deletions bin", "archive": "Archive", "snoozed": "Snoozed", "inbox": "Inbox"}


def _label(slug: str | None) -> str:
    return _FOLDER_LABEL.get(slug or "", slug or "?")


def _state(message: dict[str, Any], folders: Folders) -> dict[str, Any]:
    return {
        "message_id": message["id"],
        "thread_id": message.get("thread_id"),
        "subject": message.get("subject"),
        "folder": folders.ref(message.get("folder_id")),
        "is_read": bool(message.get("is_read")),
        "is_flagged": bool(message.get("is_flagged")),
        "is_pinned": bool(message.get("is_pinned")),
        "categories": category_names(message),
        "snoozed_until": message.get("snoozed_until"),
    }


def _readback(message_id: int) -> dict[str, Any]:
    return _state(mailbox.load_message(message_id), Folders())


def _not_in(message: dict[str, Any], slugs: set[str], action: str, hint: str = "") -> None:
    slug = message.get("folder_slug")
    if slug in slugs:
        raise ToolError(f"{action} is not offered for a message in {_label(slug)}." + (f" {hint}" if hint else ""))


def _not_draft(message: dict[str, Any], action: str) -> None:
    if message.get("is_draft"):
        raise ToolError(f"{action} is not offered for a draft; drafts are sent (send_draft) or discarded (delete_draft).")


def register(mcp: FastMCP) -> None:
    # ------------------------------------------------------------------ read state

    @mcp.tool(annotations=mutating("Mark As Read"))
    def mark_as_read(message_id: int) -> dict[str, Any]:
        """Mark a message as read (context menu 'Mark as read'). Reading it with get_message does not do this."""
        client.patch(f"/api/messages/{int(message_id)}/read", not_found=f"No message with id {message_id}.")
        return {"marked_read": True, **_readback(message_id)}

    @mcp.tool(annotations=mutating("Mark As Unread"))
    def mark_as_unread(message_id: int) -> dict[str, Any]:
        """Mark a message as unread (context menu 'Mark as unread'); it shows in bold and counts as unread again."""
        client.patch(f"/api/messages/{int(message_id)}/unread", not_found=f"No message with id {message_id}.")
        return {"marked_unread": True, **_readback(message_id)}

    # ------------------------------------------------------------------ flag / pin

    @mcp.tool(annotations=mutating("Flag Message"))
    def flag_message(message_id: int, flagged: bool = True) -> dict[str, Any]:
        """Flag a message, or clear its flag with flagged=false (context menu 'Flag' / 'Unflag')."""
        message = mailbox.load_message(message_id)
        if bool(message.get("is_flagged")) == flagged:
            return {"changed": False, "note": f"The message is already {'flagged' if flagged else 'not flagged'}.",
                    **_state(message, Folders())}
        client.patch(f"/api/messages/{int(message_id)}/toggle-flag")
        return {"changed": True, **_readback(message_id)}

    @mcp.tool(annotations=mutating("Pin Message"))
    def pin_message(message_id: int, pinned: bool = True) -> dict[str, Any]:
        """Pin a message to the top of its folder's list, or unpin it with pinned=false.

        Not offered in Deleted Items, Junk Email, Archive or Drafts (as in the context menu).
        """
        message = mailbox.load_message(message_id)
        _not_in(message, {"trash", "junk", "archive", "drafts", "deletions"}, "Pin / Unpin")
        if bool(message.get("is_pinned")) == pinned:
            return {"changed": False, "note": f"The message is already {'pinned' if pinned else 'not pinned'}.",
                    **_state(message, Folders())}
        client.patch(f"/api/messages/{int(message_id)}/toggle-pin")
        return {"changed": True, **_readback(message_id)}

    # ------------------------------------------------------------------ categories

    def _toggle_category(message_id: int, category: str, want: bool, whole_conversation: bool) -> dict[str, Any]:
        message = mailbox.load_message(message_id)
        cat = mailbox.resolve_category(category)
        has = any(int(c["id"]) == int(cat["id"]) for c in message.get("categories") or [])
        if has == want and not whole_conversation:
            return {"changed": False, "note": f"The message {'already has' if want else 'does not have'} "
                    f"the category '{cat['name']}'.", **_state(message, Folders())}
        if has == want and whole_conversation:
            # The toggle decides its direction from this message; bring it to the opposite state
            # first would change other rows, so report instead of guessing.
            return {"changed": False, "note": f"This message {'already has' if want else 'does not have'} the "
                    f"category '{cat['name']}', and the conversation-wide toggle follows this message.",
                    **_state(message, Folders())}
        params: dict[str, Any] = {"category_id": cat["id"]}
        if whole_conversation:
            params["apply_to_thread"] = "true"
        out = client.post(f"/api/messages/{int(message_id)}/categorize", params=params)
        return {"changed": True, "category": cat["name"], "action": out.get("action"),
                "messages_changed": out.get("affected_count"), **_readback(message_id)}

    @mcp.tool(annotations=additive("Categorize Message"))
    def categorize_message(message_id: int, category: str, whole_conversation: bool = False) -> dict[str, Any]:
        """Give a message a category (Categorize > <category>); a category it already has stays.

        Args:
            message_id: the message.
            category: category id or name (list_categories).
            whole_conversation: apply it to every message of the conversation, as categorising
                from the reading pane / ribbon does; default only this message (context menu).
        """
        return _toggle_category(message_id, category, True, whole_conversation)

    @mcp.tool(annotations=mutating("Remove Category From Message"))
    def remove_category_from_message(message_id: int, category: str, whole_conversation: bool = False) -> dict[str, Any]:
        """Take a category off a message (the X on its category pill, or the ticked entry under Categorize)."""
        return _toggle_category(message_id, category, False, whole_conversation)

    @mcp.tool(annotations=mutating("Clear Categories"))
    def clear_categories(message_id: int) -> dict[str, Any]:
        """Remove every category from a message (Categorize > Clear categories)."""
        out = client.delete(f"/api/messages/{int(message_id)}/categorize", not_found=f"No message with id {message_id}.")
        return {"removed": (out or {}).get("removed_count"), **_readback(message_id)}

    # ------------------------------------------------------------------ snooze

    @mcp.tool(annotations=mutating("Snooze Message"))
    def snooze_message(
        message_id: int,
        preset: SnoozePreset | None = None,
        snooze_date: str | None = None,
        snooze_time: str | None = None,
    ) -> dict[str, Any]:
        """Snooze a message: it moves to Snoozed until the chosen time, then returns. (The app stores only the
        date of the chosen time, at 00:00 - as it does for the UI's snooze.)

        Choose a Snooze menu preset - later_today (22:00, offered before 22:00), tomorrow (08:00),
        this_weekend (Saturday 10:00), next_week (Monday 08:00) - or 'Choose a date': snooze_date
        (YYYY-MM-DD) with snooze_time from the dialog's list (HH:MM in 30-minute steps). Times are
        the workspace's local time (get_profile) and must be later than its current time.
        """
        message = mailbox.load_message(message_id)
        _not_draft(message, "Snooze")
        _not_in(message, {"junk", "snoozed", "deletions"}, "Snooze",
                "A snoozed message is unsnoozed with unsnooze_message." if message.get("folder_slug") == "snoozed" else "")
        if preset is not None and (snooze_date or snooze_time):
            raise ToolError("Give a preset or snooze_date + snooze_time, not both.")
        if preset is not None:
            moment = clock.snooze_preset(preset)
        elif snooze_date and snooze_time:
            moment = clock.custom_snooze(snooze_date, snooze_time)
        else:
            options = ", ".join(o["preset"] for o in clock.preset_options())
            raise ToolError(f"Choose a preset ({options}) or give snooze_date and snooze_time.")
        clock.require_future(moment, "The snooze time")
        client.patch(f"/api/messages/{int(message_id)}/snooze", params={"until": clock.to_js_iso(moment)})
        state = _readback(message_id)
        state["snoozed_until_requested"] = clock.describe(moment)
        state["note"] = (
            "The app keeps only the date of a snooze time: it stores the chosen day at 00:00, for the snooze menu "
            "and the dialog alike."
        )
        return state

    @mcp.tool(annotations=mutating("Unsnooze Message"))
    def unsnooze_message(message_id: int) -> dict[str, Any]:
        """Unsnooze a message now (Snooze > Unsnooze): it goes back to the folder it was snoozed from."""
        message = mailbox.load_message(message_id)
        if not message.get("snoozed_until") and message.get("folder_slug") != "snoozed":
            raise ToolError(f"Message {message_id} is not snoozed (it is in {_label(message.get('folder_slug'))}).")
        client.patch(f"/api/messages/{int(message_id)}/unsnooze")
        return {"unsnoozed": True, **_readback(message_id)}

    # ------------------------------------------------------------------ move / copy / archive / delete

    def _move(message: dict[str, Any], slug: str) -> dict[str, Any]:
        out = client.patch(f"/api/messages/{int(message['id'])}/move", params={"folder_slug": slug})
        return {"moved": True, "from_folder_id": out.get("original_folder_id"), **_readback(int(message["id"]))}

    @mcp.tool(annotations=mutating("Move Message"))
    def move_message(message_id: int, folder: str) -> dict[str, Any]:
        """Move a message to another folder (Move > <folder>, or Move to a different folder...).

        folder: id, name or path of any mail folder - system folders (Inbox, Archive, Junk Email,
        Sent Items, Deleted Items) and their subfolders, or your own folders. Drafts, Snoozed and the
        Deletions bin are not move destinations; drafts themselves cannot be moved.
        """
        message = mailbox.load_message(message_id)
        _not_draft(message, "Move")
        folders = Folders()
        target = folders.resolve(folder)
        if target["slug"] in mailbox.NOT_A_MOVE_TARGET:
            raise ToolError(f"{target['name']} is not a destination the Move menu offers.")
        if int(target["id"]) == int(message.get("folder_id") or -1):
            return {"moved": False, "note": f"The message is already in {folders.path(target)}.", **_state(message, folders)}
        return _move(message, str(target["slug"]))

    @mcp.tool(annotations=additive("Copy Message"))
    def copy_message(message_id: int, folder: str) -> dict[str, Any]:
        """Put a copy of a message in another folder (Move > Copy to a folder); the original stays."""
        message = mailbox.load_message(message_id)
        _not_draft(message, "Copy")
        target = Folders().resolve(folder)
        if target["slug"] in mailbox.NOT_A_MOVE_TARGET:
            raise ToolError(f"{target['name']} is not a destination the Copy menu offers.")
        try:
            out = client.post(f"/api/messages/{int(message_id)}/copy", params={"folder_slug": target["slug"]})
        except client.BackendError as exc:
            if exc.status >= 500:
                raise ToolError(
                    "The app could not copy this message (its copy route answered HTTP 500): the route fails for a "
                    "message that carries files - attachments or pictures inside the body - because it does not carry "
                    "their content over. Nothing was copied; move_message, or forward_message with the files, are the "
                    "alternatives."
                ) from exc
            raise
        return {"copied": True, "original_message_id": message_id, "copy_message_id": out.get("new_message_id"),
                **_readback(int(out.get("new_message_id")))}

    @mcp.tool(annotations=mutating("Archive Message"))
    def archive_message(message_id: int) -> dict[str, Any]:
        """Move a message to Archive (the Archive button). Not offered in Junk Email, Drafts,
        Deleted Items or the Deletions bin."""
        message = mailbox.load_message(message_id)
        _not_draft(message, "Archive")
        _not_in(message, {"junk", "drafts", "trash", "deletions"}, "Archive")
        if message.get("folder_slug") == "archive":
            return {"moved": False, "note": "The message is already in Archive.", **_state(message, Folders())}
        return _move(message, "archive")

    @mcp.tool(annotations=mutating("Delete Message"))
    def delete_message(message_id: int) -> dict[str, Any]:
        """Delete a message (the Delete button): it moves to Deleted Items, where it can be restored.

        A draft is discarded instead (as Delete does in Drafts). A message already in Deleted Items
        or in the Deletions bin is deleted from there with permanently_delete_message - the app
        asks for confirmation first, because that step cannot be undone with Restore.
        """
        message = mailbox.load_message(message_id)
        slug = message.get("folder_slug")
        if message.get("is_draft") and slug == "drafts":
            client.delete(f"/api/messages/drafts/{int(message_id)}")
            return {"deleted": True, "draft_discarded": True, "message_id": message_id, "subject": message.get("subject")}
        if slug in ("trash", "deletions"):
            raise ToolError(
                f"Message {message_id} is already in {_label(slug)}. Deleting it from there is the permanent delete "
                "the app confirms first: use permanently_delete_message."
            )
        return _move(message, "trash")

    @mcp.tool(annotations=mutating("Permanently Delete Message"))
    def permanently_delete_message(message_id: int) -> dict[str, Any]:
        """Delete a message that is already in Deleted Items or in the Deletions bin (confirmed).

        Two steps, as in the app: deleting from Deleted Items moves the message to the hidden
        Deletions bin ("Recover items deleted from this folder", still recoverable with
        restore_message); deleting it from the Deletions bin removes it for good, with its
        attachments, recipients and categories. A message elsewhere must first be deleted with
        delete_message.
        """
        message = mailbox.load_message(message_id)
        slug = message.get("folder_slug")
        if slug not in ("trash", "deletions"):
            raise ToolError(
                f"Message {message_id} is in {_label(slug)}. Only a message in Deleted Items or the Deletions bin "
                "is permanently deleted; delete_message moves it to Deleted Items first."
            )
        out = client.delete(f"/api/messages/{int(message_id)}")
        if (out or {}).get("purged") is False:
            return {"deleted": True, "removed_for_good": False, "moved_to": "deletions", **_readback(message_id),
                    "note": "Moved to the Deletions bin. Call permanently_delete_message again to remove it for good."}
        return {"deleted": True, "removed_for_good": True, "message_id": message_id, "subject": message.get("subject")}

    @mcp.tool(annotations=mutating("Restore Deleted Message"))
    def restore_message(message_id: int) -> dict[str, Any]:
        """Bring back a deleted message to the folder it was deleted from (Inbox when unknown):
        'Restore' in Deleted Items, 'Recover' in the Deletions bin."""
        message = mailbox.load_message(message_id)
        slug = message.get("folder_slug")
        if slug == "trash":
            client.patch(f"/api/messages/{int(message_id)}/restore")
        elif slug == "deletions":
            client.patch(f"/api/messages/{int(message_id)}/recover")
        else:
            raise ToolError(f"Message {message_id} is in {_label(slug)}, not in Deleted Items or the Deletions bin.")
        return {"restored": True, **_readback(message_id)}

    # ------------------------------------------------------------------ junk / phishing / ignore

    @mcp.tool(annotations=mutating("Report Junk"))
    def report_junk(message_id: int) -> dict[str, Any]:
        """Report a message as junk (Report > Report junk, confirmed): it moves to Junk Email; the
        sender is not blocked. Not offered in Sent Items, Drafts or Junk Email itself."""
        message = mailbox.load_message(message_id)
        _not_draft(message, "Report")
        _not_in(message, {"sent", "junk", "drafts", "deletions"}, "Report junk",
                "In Junk Email the menu offers 'Report not junk' (report_not_junk)." if message.get("folder_slug") == "junk" else "")
        return _move(message, "junk")

    @mcp.tool(annotations=mutating("Report Not Junk"))
    def report_not_junk(message_id: int) -> dict[str, Any]:
        """For a message in Junk Email: Report > Report not junk - it moves back to the Inbox."""
        message = mailbox.load_message(message_id)
        if message.get("folder_slug") != "junk":
            raise ToolError(f"Report not junk is only offered in Junk Email; message {message_id} is in {_label(message.get('folder_slug'))}.")
        return _move(message, "inbox")

    @mcp.tool(annotations=mutating("Report Phishing"))
    def report_phishing(message_id: int) -> dict[str, Any]:
        """Report a message as phishing (Report > Report phishing > 'Report and block'): it moves to
        Junk Email and its sender is added to the blocked senders. Not offered in Sent Items or Drafts."""
        message = mailbox.load_message(message_id)
        _not_draft(message, "Report")
        _not_in(message, {"sent", "drafts", "deletions"}, "Report phishing")
        out = client.post(f"/api/messages/{int(message_id)}/report-phishing")
        return {"reported": True, "sender_blocked": out.get("sender_email"), **_readback(message_id)}

    @mcp.tool(annotations=mutating("Ignore Conversation"))
    def ignore_conversation(message_id: int) -> dict[str, Any]:
        """Ignore the message's conversation (Ignore, confirmed): its messages - outside Sent Items -
        move to Deleted Items, and later messages of the conversation go there too.

        Not offered in Junk Email, Sent Items, Drafts or Deleted Items (there it is 'Stop ignoring').
        """
        message = mailbox.load_message(message_id)
        _not_draft(message, "Ignore")
        _not_in(message, {"junk", "sent", "drafts", "trash", "deletions"}, "Ignore",
                "Use stop_ignoring_conversation for a message in Deleted Items." if message.get("folder_slug") == "trash" else "")
        out = client.post(f"/api/messages/{int(message_id)}/ignore-conversation")
        return {
            "ignored": True,
            "conversation_subject": out.get("normalized_subject"),
            "moved_to_deleted_items": out.get("deleted_message_ids") or [],
            "message_id": message_id,
        }

    @mcp.tool(annotations=mutating("Stop Ignoring Conversation"))
    def stop_ignoring_conversation(message_id: int) -> dict[str, Any]:
        """Stop ignoring a conversation ('Stop ignoring' on a message in Deleted Items, confirmed):
        its messages in Deleted Items return to the Inbox and new ones are no longer deleted."""
        message = mailbox.load_message(message_id)
        if message.get("folder_slug") != "trash":
            raise ToolError(
                f"'Stop ignoring' is offered on a message in Deleted Items; message {message_id} is in "
                f"{_label(message.get('folder_slug'))}."
            )
        out = client.post(f"/api/messages/{int(message_id)}/stop-ignoring")
        return {
            "stopped_ignoring": True,
            "conversation_subject": out.get("normalized_subject"),
            "ignore_entries_removed": out.get("removed_ignored_rows"),
            "moved_to_inbox": out.get("moved_message_ids") or [],
            "message_id": message_id,
        }
