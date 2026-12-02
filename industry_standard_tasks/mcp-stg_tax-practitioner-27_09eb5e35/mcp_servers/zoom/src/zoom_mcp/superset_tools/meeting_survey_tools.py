"""Polls / quizzes in a meeting, and the survey shown after a meeting.

Backed by ``/api/rest/poll/{meeting}/{survey}/…`` (the meeting room's Polls dialog) and
``/api/rest/meeting/{meeting}/survey`` (the Survey tab of the meeting page). Both key their
rows on the 11-digit meeting number, exactly as the UI does.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _survey_builder as builder
from zoom_mcp.superset_tools._common import fail, meeting_number, mutating, ro, run
from zoom_mcp.superset_tools.survey_tools import resolve_survey


def _ms(value: Any) -> str | None:
    if not value:
        return None
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).isoformat()


def _poll_state(launched_at: Any, ended_at: Any) -> str:
    if not launched_at:
        return "not_launched"
    return "ended" if ended_at else "launched"


def _require_poll(survey_ref: str) -> dict[str, Any]:
    info = resolve_survey(survey_ref)
    if info["type"] not in (2, 3):
        raise fail(
            f"Survey {info['survey_id']} ('{info['name']}') is a {info['survey_type']}, not a "
            "poll or quiz. Only polls and quizzes can be launched in a meeting; use "
            "attach_survey_to_meeting for a survey."
        )
    return info


def _launch_view(number: str, info: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    result = payload.get("result") or {}
    return {
        "meeting_id": number,
        "survey_id": info["survey_id"],
        "name": info["name"],
        "state": _poll_state(result.get("launchedAt"), result.get("endedAt")),
        "launched_at": _ms(result.get("launchedAt")),
        "ended_at": _ms(result.get("endedAt")),
    }


def _meeting_survey_view(number: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    result = (payload or {}).get("result")
    if result is None:
        return {"meeting_id": number, "survey": None}
    return {
        "meeting_id": number,
        "survey": {
            "survey_id": result["surveyId"],
            "name": result["name"],
            "question_count": result["questionCount"],
            "anonymous": result["anonymous"],
            "show_in_browser": result["showInBrowser"],
        },
    }


def register_meeting_survey_tools(mcp: FastMCP) -> None:
    """Register meeting poll and meeting survey tools."""

    @mcp.tool(
        name="list_meeting_polls",
        description=(
            "List the polls and quizzes you can run in a meeting, with each one's state for that "
            "meeting: 'not_launched', 'launched' (active, accepting answers) or 'ended', plus "
            "launch / end times. Use it to pick the survey_id for launch_meeting_poll / "
            "end_meeting_poll."
        ),
        structured_output=True,
        annotations=ro("List Meeting Polls"),
    )
    async def list_meeting_polls(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            result = client.get(f"/api/rest/poll/{number}/v2")["result"]
            polls = []
            for s in result.get("surveyList") or []:
                polls.append(
                    {
                        "survey_id": s["surveyId"],
                        "name": s["name"],
                        "survey_type": builder.TYPE_TO_KIND.get(s["type"], s["type"]),
                        "question_count": s["questionCount"],
                        "state": _poll_state(s.get("launchedAt"), s.get("endedAt")),
                        "launched_at": _ms(s.get("launchedAt")),
                        "ended_at": _ms(s.get("endedAt")),
                    }
                )
            return {"meeting_id": number, "total": len(polls), "polls": polls}

        return await run(_run)

    @mcp.tool(
        name="launch_meeting_poll",
        description=(
            "Launch a poll or quiz in a meeting ('Launch' in the Polls dialog), making it active "
            "for participants. Sets launched_at and clears any earlier ended_at for that poll in "
            "that meeting (so a finished poll can be relaunched). survey_id must be a poll or "
            "quiz from your library (create one with create_survey(survey_type='poll'))."
        ),
        structured_output=True,
        annotations=mutating("Launch Meeting Poll"),
    )
    async def launch_meeting_poll(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        survey_id: Annotated[str, Field(description="survey_id of the poll or quiz (list_meeting_polls / list_surveys).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            info = _require_poll(survey_id)
            payload = client.post(f"/api/rest/poll/{number}/{info['survey_id']}/launch", {})
            return _launch_view(number, info, payload)

        return await run(_run)

    @mcp.tool(
        name="end_meeting_poll",
        description=(
            "End a poll or quiz that is running in a meeting ('End Poll'), so participants can no "
            "longer answer. Sets ended_at. Fails if the poll has not been launched in that "
            "meeting."
        ),
        structured_output=True,
        annotations=mutating("End Meeting Poll"),
    )
    async def end_meeting_poll(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        survey_id: Annotated[str, Field(description="survey_id of the poll or quiz (list_meeting_polls / list_surveys).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            info = _require_poll(survey_id)
            payload = client.post(f"/api/rest/poll/{number}/{info['survey_id']}/end", {})
            return _launch_view(number, info, payload)

        return await run(_run)

    @mcp.tool(
        name="get_meeting_survey",
        description=(
            "Get the survey attached to a meeting (the Survey tab of the meeting page): its "
            "survey_id, name, question count and whether it is shown in the browser when the "
            "meeting ends. 'survey' is null when none is attached."
        ),
        structured_output=True,
        annotations=ro("Get Meeting Survey"),
    )
    async def get_meeting_survey(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            return _meeting_survey_view(number, client.get(f"/api/rest/meeting/{number}/survey"))

        return await run(_run)

    @mcp.tool(
        name="attach_survey_to_meeting",
        description=(
            "Attach a survey to a meeting so participants get it when the meeting ends ('Select "
            "Survey' on the meeting's Survey tab). A meeting holds one survey: attaching replaces "
            "whatever was linked to the meeting before (including poll launch state) and turns "
            "'show in the browser' on. survey_id must be a survey (not a poll or quiz) from your "
            "library."
        ),
        structured_output=True,
        annotations=mutating("Attach Survey To Meeting"),
    )
    async def attach_survey_to_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        survey_id: Annotated[str, Field(description="survey_id of the survey (list_surveys).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            info = resolve_survey(survey_id)
            if info["type"] != 4:
                raise fail(
                    f"Survey {info['survey_id']} ('{info['name']}') is a {info['survey_type']}; "
                    "only a survey can be attached to a meeting. Polls and quizzes are run with "
                    "launch_meeting_poll."
                )
            payload = client.post(f"/api/rest/meeting/{number}/survey", {"surveyId": info["survey_id"]})
            return _meeting_survey_view(number, payload)

        return await run(_run)

    @mcp.tool(
        name="set_meeting_survey_show_in_browser",
        description=(
            "Turn 'Show in the browser when the meeting ends' on or off for the survey attached "
            "to a meeting. Fails if the meeting has no survey attached."
        ),
        structured_output=True,
        annotations=mutating("Set Meeting Survey Show In Browser"),
    )
    async def set_meeting_survey_show_in_browser(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        show_in_browser: Annotated[bool, Field(description="true to show the survey in the browser.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            payload = client.patch(
                f"/api/rest/meeting/{number}/survey",
                {"showInBrowser": show_in_browser},
                not_found=f"Meeting {number} has no survey attached. Use attach_survey_to_meeting first.",
            )
            return _meeting_survey_view(number, payload)

        return await run(_run)

    @mcp.tool(
        name="detach_survey_from_meeting",
        description=(
            "Remove the survey from a meeting ('Remove' on the meeting's Survey tab) so it no "
            "longer appears after the meeting. The survey itself stays in your library. Fails if "
            "the meeting has no survey attached."
        ),
        structured_output=True,
        annotations=mutating("Detach Survey From Meeting"),
    )
    async def detach_survey_from_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            current = _meeting_survey_view(number, client.get(f"/api/rest/meeting/{number}/survey"))
            if current["survey"] is None:
                raise fail(f"Meeting {number} has no survey attached, nothing to remove.")
            try:
                client.delete(f"/api/rest/meeting/{number}/survey")
            except client.BackendError as exc:
                if exc.status >= 500:
                    raise fail(
                        f"The backend could not detach the survey from meeting {number}: it "
                        "fails when polls are also linked to the same meeting (launched after "
                        "the survey was attached). This is a backend limitation the web UI hits "
                        "too."
                    ) from exc
                raise
            return {"meeting_id": number, "detached": current["survey"], "survey": None}

        return await run(_run)
