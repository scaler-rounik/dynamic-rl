"""Scheduling tools: schedule / edit a meeting, trash and recover, save as template.

Every write goes through the route the web UI calls (``/api/v1/meetings…``,
``/api/v1/meeting-templates``). Editing mirrors the Edit Meeting form: load the stored meeting,
change the requested fields, send the whole form back.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _meeting_form as form_rules
from zoom_mcp.superset_tools._common import (
    additive,
    backend_now,
    fail,
    invite_link,
    meeting_identity,
    mutating,
    public_meeting,
    resolve_meeting,
    run,
)
from zoom_mcp.superset_tools._meeting_form import (
    LanguageInterpreter,
    Recurrence,
    SignLanguageInterpreter,
)

Encryption = Literal["enhanced", "e2e"]
AudioOption = Literal["telephone", "computerAudio", "both"]
AutoRecording = Literal["none", "local", "cloud"]
RegionMode = Literal["allow", "block"]

_SETTINGS_DOC = (
    "date: YYYY-MM-DD (or MM/DD/YYYY). time: 24-hour 'HH:MM' or 'h:mm AM/PM', in 5-minute steps. "
    "duration_minutes: 5-1440 in steps of 5 (the form has an hours 0-24 and a minutes dropdown). "
    "time_zone: a label of the Time Zone dropdown such as '(GMT-06:00) Central Time (US and "
    "Canada)' (see list_field_options('meeting_time_zones')). passcode: '' turns the passcode "
    "off. At least one security option must stay on: a passcode, waiting_room, or "
    "require_authentication (the last one only satisfies the form's check — this app does not "
    "store it). encryption: 'enhanced' | 'e2e'. audio_option: 'telephone' | 'computerAudio' | "
    "'both'. auto_recording: 'none' | 'local' | 'cloud'. invitees: email addresses or directory "
    "names. alternative_hosts: directory users (see search_users). region_block_countries: ISO "
    "codes or country names, [] turns region blocking off; region_block_mode 'allow' | 'block'. "
    "language_interpreters / sign_language_interpreters: a non-empty list enables that kind of "
    "interpretation, [] disables it."
)


def _today_mdy() -> str:
    """The app's 'today' (the backend clock may be frozen via app.config current_date)."""
    now = backend_now()
    return f"{now.month:02d}/{now.day:02d}/{now.year:04d}"


def _overlay(
    form: dict[str, Any],
    *,
    topic: str | None,
    description: str | None,
    date: str | None,
    time: str | None,
    duration_minutes: int | None,
    time_zone: str | None,
    passcode: str | None,
    waiting_room: bool | None,
    encryption: str | None,
    host_video: bool | None,
    participant_video: bool | None,
    audio_option: str | None,
    join_before_host: bool | None,
    mute_upon_entry: bool | None,
    auto_recording: str | None,
    invitees: list[str] | None,
    alternative_hosts: list[str] | None,
    region_block_countries: list[str] | None,
    region_block_mode: str | None,
    language_interpreters: list[LanguageInterpreter] | None,
    sign_language_interpreters: list[SignLanguageInterpreter] | None,
    recurring: bool | None,
    recurrence: Recurrence | None,
) -> None:
    """Apply the caller's changes to the form state, exactly as typing into the form would."""
    if topic is not None:
        form["topic"] = topic
    if description is not None:
        form["description"] = description
    if date is not None:
        form["date"] = form_rules.parse_date(date)
    if time is not None:
        form["time"], form["ampm"] = form_rules.parse_time(time)
    if duration_minutes is not None:
        form["durationMinutes"] = form_rules.check_duration(duration_minutes)
    if time_zone is not None:
        form["timeZone"] = form_rules.resolve_time_zone(time_zone)
    if passcode is not None:
        form["passcode"] = passcode.strip()
    if waiting_room is not None:
        form["waitingRoom"] = waiting_room
    if encryption is not None:
        form["encryption"] = encryption
    if host_video is not None:
        form["hostVideo"] = "on" if host_video else "off"
    if participant_video is not None:
        form["participantVideo"] = "on" if participant_video else "off"
    if audio_option is not None:
        form["audioOption"] = audio_option
    if join_before_host is not None:
        form["joinBeforeHost"] = join_before_host
    if mute_upon_entry is not None:
        form["muteUponEntry"] = mute_upon_entry
    if auto_recording is not None:
        form["autoRecording"] = auto_recording != "none"
        if auto_recording != "none":
            form["autoRecordingTarget"] = auto_recording
    if invitees is not None:
        form["invitees"] = form_rules.resolve_invitees(invitees)
    if alternative_hosts is not None:
        form["alternativeHosts"] = form_rules.resolve_alternative_hosts(alternative_hosts)
    if region_block_mode is not None:
        form["regionBlockMode"] = region_block_mode
    if region_block_countries is not None:
        codes = form_rules.resolve_countries(region_block_countries)
        form["regionBlockCountries"] = codes
        form["regionBlock"] = len(codes) > 0
    if language_interpreters is not None:
        rows = form_rules.language_rows(language_interpreters)
        form["languageInterpreters"] = rows
        form["enableLanguageInterpretation"] = len(rows) > 0
    if sign_language_interpreters is not None:
        sign = form_rules.sign_rows(sign_language_interpreters)
        form["signLanguageChannels"] = sign
        form["signLanguageInterpretation"] = len(sign) > 0
    if recurrence is not None:
        form["recurring"] = True if recurring is None else recurring
        form["recurrence"] = form_rules.recurrence_body(recurrence, form.get("recurrence"))
    elif recurring is not None:
        form["recurring"] = recurring
        if recurring and form.get("recurrence") is None:
            form["recurrence"] = form_rules.recurrence_body(Recurrence(), None)


def _meeting_result(read: dict[str, Any], row_id: int | None = None) -> dict[str, Any]:
    """Identity of the saved meeting plus the settings the backend returned for it."""
    identity = meeting_identity(read, row_id)
    identity["passcode"] = read.get("passcode") or None
    identity["invite_link"] = invite_link(identity["meeting_id"], read.get("passcode"))
    return {**identity, "settings": read}


def register_scheduling_tools(mcp: FastMCP) -> None:
    """Register meeting scheduling, editing, trash and template tools."""

    @mcp.tool(
        name="schedule_meeting",
        description=(
            "Schedule a new meeting, as the Schedule Meeting form does. Only topic is required; "
            "anything omitted keeps the form's default: today's date at 6:00 AM, 60 minutes, time "
            "zone '(GMT-08:00) Pacific Time (US and Canada)', passcode 'K9mZg7', waiting room off, "
            "enhanced encryption, host and participant video on, audio 'both', join before host "
            "on, mute upon entry off, no automatic recording. template_id pre-fills the form from "
            "a saved template (list_meeting_templates) before your arguments are applied. "
            "use_personal_meeting_id schedules on your own Personal Meeting ID (the pmi of "
            "get_my_profile, as the form's 'Personal Meeting ID' choice does) instead of a "
            "generated one and fails if that id already has a meeting. "
            + _SETTINGS_DOC
            + " You are always the host. Returns the new meeting with its 11-digit meeting_id "
            "(row_id is null: no route reports it for a meeting nobody has joined yet)."
        ),
        structured_output=True,
        annotations=additive("Schedule Meeting"),
    )
    async def schedule_meeting(
        topic: Annotated[str, Field(description="Meeting topic / title (required, non-empty).")],
        description: Annotated[str | None, Field(description="Meeting description.")] = None,
        date: Annotated[str | None, Field(description="Start date, YYYY-MM-DD.")] = None,
        time: Annotated[str | None, Field(description="Start time, e.g. '14:30' or '2:30 PM'.")] = None,
        duration_minutes: Annotated[int | None, Field(description="Length in minutes (5-1440, step 5).")] = None,
        time_zone: Annotated[str | None, Field(description="Time Zone dropdown label.")] = None,
        passcode: Annotated[str | None, Field(description="Passcode; '' disables it.")] = None,
        waiting_room: Annotated[bool | None, Field(description="Enable the waiting room.")] = None,
        require_authentication: Annotated[bool, Field(description="Tick 'Require authentication to join' (not stored by this app).")] = False,
        encryption: Annotated[Encryption | None, Field(description="'enhanced' or 'e2e'.")] = None,
        host_video: Annotated[bool | None, Field(description="Host video on when the meeting starts.")] = None,
        participant_video: Annotated[bool | None, Field(description="Participant video on when joining.")] = None,
        audio_option: Annotated[AudioOption | None, Field(description="'telephone', 'computerAudio' or 'both'.")] = None,
        join_before_host: Annotated[bool | None, Field(description="Allow participants to join before the host.")] = None,
        mute_upon_entry: Annotated[bool | None, Field(description="Mute participants upon entry.")] = None,
        auto_recording: Annotated[AutoRecording | None, Field(description="'none', 'local' or 'cloud'.")] = None,
        invitees: Annotated[list[str] | None, Field(description="Invitee emails or directory names.")] = None,
        alternative_hosts: Annotated[list[str] | None, Field(description="Directory users (email or name).")] = None,
        region_block_countries: Annotated[list[str] | None, Field(description="Countries for region approve/block.")] = None,
        region_block_mode: Annotated[RegionMode | None, Field(description="'allow' only these, or 'block' these.")] = None,
        language_interpreters: Annotated[list[LanguageInterpreter] | None, Field(description="Language interpretation rows.")] = None,
        sign_language_interpreters: Annotated[list[SignLanguageInterpreter] | None, Field(description="Sign language interpretation rows.")] = None,
        recurring: Annotated[bool | None, Field(description="Make it a recurring meeting.")] = None,
        recurrence: Annotated[Recurrence | None, Field(description="Recurrence rule (implies recurring).")] = None,
        use_personal_meeting_id: Annotated[bool, Field(description="Use the Personal Meeting ID instead of generating one.")] = False,
        template_id: Annotated[int | None, Field(description="Meeting template to pre-fill from.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            form = form_rules.default_form(_today_mdy())
            if template_id is not None:
                templates = client.get("/api/v1/meeting-templates") or []
                match = next((t for t in templates if t.get("id") == template_id), None)
                if match is None:
                    raise fail(
                        f"template_id {template_id} does not exist. Use list_meeting_templates."
                    )
                form_rules.apply_template(form, match)
            _overlay(
                form, topic=topic, description=description, date=date, time=time,
                duration_minutes=duration_minutes, time_zone=time_zone, passcode=passcode,
                waiting_room=waiting_room, encryption=encryption, host_video=host_video,
                participant_video=participant_video, audio_option=audio_option,
                join_before_host=join_before_host, mute_upon_entry=mute_upon_entry,
                auto_recording=auto_recording, invitees=invitees,
                alternative_hosts=alternative_hosts,
                region_block_countries=region_block_countries,
                region_block_mode=region_block_mode,
                language_interpreters=language_interpreters,
                sign_language_interpreters=sign_language_interpreters,
                recurring=recurring, recurrence=recurrence,
            )
            body = form_rules.finalize(form, require_authentication)
            if use_personal_meeting_id:
                pmi = str((client.get("/api/v1/users/me") or {}).get("pmi") or "").strip()
                if not pmi:
                    raise fail(
                        "use_personal_meeting_id: your profile has no Personal Meeting ID, so the "
                        "form offers none. Set one with update_pmi_settings, or leave this off."
                    )
                body["id"] = pmi
            created = client.post("/api/v1/meetings", body)
            return _meeting_result(created)

        return await run(_run)

    @mcp.tool(
        name="update_meeting",
        description=(
            "Edit an existing scheduled meeting you host, as the Edit Meeting form does: pass only "
            "the fields to change (topic, description, date/time, duration, passcode, waiting "
            "room, encryption, host/participant video, audio options, mute upon entry, automatic "
            "recording, invitees, …); everything else is saved back unchanged. meeting_id is the "
            "11-digit meeting number or the numeric row id. invitees / "
            "alternative_hosts / interpreter lists REPLACE the stored list. "
            + _SETTINGS_DOC
            + " Fails if the meeting is in the trash or not yours."
        ),
        structured_output=True,
        annotations=mutating("Update Meeting"),
    )
    async def update_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        topic: Annotated[str | None, Field(description="New topic (non-empty).")] = None,
        description: Annotated[str | None, Field(description="New description; '' clears it.")] = None,
        date: Annotated[str | None, Field(description="New start date, YYYY-MM-DD.")] = None,
        time: Annotated[str | None, Field(description="New start time, e.g. '14:30' or '2:30 PM'.")] = None,
        duration_minutes: Annotated[int | None, Field(description="New length in minutes (5-1440, step 5).")] = None,
        time_zone: Annotated[str | None, Field(description="Time Zone dropdown label.")] = None,
        passcode: Annotated[str | None, Field(description="New passcode; '' disables it.")] = None,
        waiting_room: Annotated[bool | None, Field(description="Enable / disable the waiting room.")] = None,
        require_authentication: Annotated[bool, Field(description="Tick 'Require authentication to join' (not stored by this app).")] = False,
        encryption: Annotated[Encryption | None, Field(description="'enhanced' or 'e2e'.")] = None,
        host_video: Annotated[bool | None, Field(description="Host video on / off.")] = None,
        participant_video: Annotated[bool | None, Field(description="Participant video on / off.")] = None,
        audio_option: Annotated[AudioOption | None, Field(description="'telephone', 'computerAudio' or 'both'.")] = None,
        join_before_host: Annotated[bool | None, Field(description="Allow joining before the host.")] = None,
        mute_upon_entry: Annotated[bool | None, Field(description="Mute participants upon entry.")] = None,
        auto_recording: Annotated[AutoRecording | None, Field(description="'none', 'local' or 'cloud'.")] = None,
        invitees: Annotated[list[str] | None, Field(description="Full replacement invitee list.")] = None,
        alternative_hosts: Annotated[list[str] | None, Field(description="Full replacement alternative-host list.")] = None,
        region_block_countries: Annotated[list[str] | None, Field(description="Countries for region approve/block; [] disables.")] = None,
        region_block_mode: Annotated[RegionMode | None, Field(description="'allow' or 'block'.")] = None,
        language_interpreters: Annotated[list[LanguageInterpreter] | None, Field(description="Replacement language interpretation rows.")] = None,
        sign_language_interpreters: Annotated[list[SignLanguageInterpreter] | None, Field(description="Replacement sign language rows.")] = None,
        recurring: Annotated[bool | None, Field(description="Turn recurrence on / off.")] = None,
        recurrence: Annotated[Recurrence | None, Field(description="New recurrence rule.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            changes = (
                topic, description, date, time, duration_minutes, time_zone, passcode,
                waiting_room, encryption, host_video, participant_video, audio_option,
                join_before_host, mute_upon_entry, auto_recording, invitees, alternative_hosts,
                region_block_countries, region_block_mode, language_interpreters,
                sign_language_interpreters, recurring, recurrence,
            )
            if all(value is None for value in changes):
                # Saving the untouched form still rewrites the row (invitees are re-created).
                raise fail(
                    "Nothing to change: pass at least one field to edit (topic, description, "
                    "date, time, duration_minutes, passcode, waiting_room, …)."
                )
            info = resolve_meeting(meeting_id)
            number = str(info["meeting_id"])
            if info["read"] is None:
                raise fail(f"Meeting {number} is not one of your scheduled meetings: only its host can edit it.")
            form = form_rules.form_from_meeting(info["read"])
            _overlay(
                form, topic=topic, description=description, date=date, time=time,
                duration_minutes=duration_minutes, time_zone=time_zone, passcode=passcode,
                waiting_room=waiting_room, encryption=encryption, host_video=host_video,
                participant_video=participant_video, audio_option=audio_option,
                join_before_host=join_before_host, mute_upon_entry=mute_upon_entry,
                auto_recording=auto_recording, invitees=invitees,
                alternative_hosts=alternative_hosts,
                region_block_countries=region_block_countries,
                region_block_mode=region_block_mode,
                language_interpreters=language_interpreters,
                sign_language_interpreters=sign_language_interpreters,
                recurring=recurring, recurrence=recurrence,
            )
            body = form_rules.finalize(form, require_authentication)
            updated = client.patch(f"/api/v1/meetings/{number}", body)
            return _meeting_result(updated, info["row_id"])

        return await run(_run)

    @mcp.tool(
        name="delete_meeting",
        description=(
            "Delete a meeting you host by moving it to the trash (soft delete: deleted_at is set, "
            "the row stays and can be restored with recover_meeting). meeting_id is the 11-digit "
            "meeting number or the numeric row id. Fails if it is already in the trash. Keep the "
            "returned 11-digit meeting_id: the trash tools take only that."
        ),
        structured_output=True,
        annotations=mutating("Delete Meeting"),
    )
    async def delete_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_meeting(meeting_id)
            client.delete(
                f"/api/v1/meetings/{info['meeting_id']}",
                not_found=f"Meeting {info['meeting_id']} is not one of your active meetings.",
            )
            after = resolve_meeting(info["meeting_id"], allow_trashed=True)
            return {"trashed": True, **public_meeting({**after, "row_id": info["row_id"]})}

        return await run(_run)

    @mcp.tool(
        name="recover_meeting",
        description=(
            "Restore a meeting from the trash back to the meetings list (clears deleted_at). "
            "meeting_id is the 11-digit meeting number from list_trashed_meetings (the trash is "
            "addressed by meeting number only). Fails if the meeting is not in the trash."
        ),
        structured_output=True,
        annotations=mutating("Recover Trashed Meeting"),
    )
    async def recover_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number of a meeting in the trash.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_meeting(meeting_id, allow_trashed=True)
            if not info["in_trash"]:
                raise fail(f"Meeting {info['meeting_id']} is not in the trash, nothing to recover.")
            client.post(
                f"/api/v1/meetings/{info['meeting_id']}/recover",
                not_found=f"Meeting {info['meeting_id']} is not in your trash.",
            )
            return {"recovered": True, **public_meeting(resolve_meeting(info["meeting_id"]))}

        return await run(_run)

    @mcp.tool(
        name="permanently_delete_meeting",
        description=(
            "Permanently delete ONE meeting that is already in the trash. The row is physically "
            "removed (with its invitees, participants and chat) and cannot be recovered. "
            "meeting_id is the 11-digit meeting number from list_trashed_meetings. "
            "Fails if the meeting is not in the trash — use delete_meeting first."
        ),
        structured_output=True,
        annotations=mutating("Permanently Delete Trashed Meeting"),
    )
    async def permanently_delete_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number of a meeting in the trash.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_meeting(meeting_id, allow_trashed=True)
            if not info["in_trash"]:
                raise fail(
                    f"Meeting {info['meeting_id']} is not in the trash. Only trashed meetings can "
                    "be permanently deleted; call delete_meeting first."
                )
            client.delete(
                f"/api/v1/meetings/trashcan/{info['meeting_id']}",
                not_found=f"Meeting {info['meeting_id']} is not in your trash.",
            )
            return {"permanently_deleted": True, "meeting_id": info["meeting_id"], "topic": info["topic"]}

        return await run(_run)

    @mcp.tool(
        name="empty_meeting_trash",
        description=(
            "Permanently delete ALL meetings currently in your trash ('Delete All' on the "
            "Recently Deleted page). Irreversible. Returns the meetings that were removed."
        ),
        structured_output=True,
        annotations=mutating("Delete All Trashed Meetings"),
    )
    async def empty_meeting_trash() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            before = client.get("/api/v1/meetings/trashcan/list") or []
            client.delete("/api/v1/meetings/trashcan/list")
            removed = [{"meeting_id": m["id"], "topic": m["topic"]} for m in before]
            return {"permanently_deleted_count": len(removed), "permanently_deleted": removed}

        return await run(_run)

    @mcp.tool(
        name="save_meeting_as_template",
        description=(
            "Save the settings of one of your meetings as a reusable meeting template "
            "('Save as Template' on the meeting page). name is required, is trimmed and may be at "
            "most 255 characters; it must not duplicate one of your existing template names. "
            "meeting_id is the 11-digit meeting number or the row id."
        ),
        structured_output=True,
        annotations=additive("Save Meeting As Template"),
    )
    async def save_meeting_as_template(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        name: Annotated[str, Field(description="Template name (1-255 characters).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            trimmed = name.strip()
            if not trimmed:
                raise fail("name is required: the template name cannot be empty.")
            if len(trimmed) > 255:
                raise fail("name is too long: a template name may be at most 255 characters.")
            info = resolve_meeting(meeting_id)
            return client.post(
                "/api/v1/meeting-templates",
                {"name": trimmed, "meeting_id": info["meeting_id"]},
                not_found=f"Meeting {info['meeting_id']} is not one of your active meetings.",
            )

        return await run(_run)
