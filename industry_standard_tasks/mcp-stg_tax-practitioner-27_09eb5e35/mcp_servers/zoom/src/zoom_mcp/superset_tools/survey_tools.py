"""Survey library tools: list, read, create, edit, duplicate, star, close, delete.

Backed by ``/api/rest/user/survey/*`` — the routes the Surveys page and the survey builder
call. "Survey" here covers the three kinds the library holds: surveys, polls and quizzes.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _survey_builder as builder
from zoom_mcp.superset_tools._common import additive, fail, mutating, ro, run
from zoom_mcp.superset_tools._survey_builder import SurveyKind, SurveyQuestionInput

_BASE = "/api/rest/user/survey"


def resolve_survey(ref: str | int) -> dict[str, Any]:
    """Find one of your surveys, polls or quizzes by its ``survey_id`` (the id the library and
    every survey route use). Deleted surveys are not found."""
    text = str(ref).strip()
    try:
        payload = client.get(f"{_BASE}/get_survey", params={"surveyId": text}) if text else None
    except client.BackendError as exc:
        if exc.status not in (404, 422):
            raise
        payload = None
    row = (payload or {}).get("result")
    if row is None:
        raise fail(
            f"No survey matches survey_id {ref!r}. Use list_surveys to find the survey_id of a "
            "survey, poll or quiz (deleted ones cannot be used)."
        )
    return {
        "survey_id": row["surveyId"],
        "name": row["name"],
        "type": row["type"],
        "survey_type": builder.TYPE_TO_KIND.get(row["type"], row["type"]),
        "status": "closed" if row["status"] == 1 else "open",
        "starred": bool(row["starred"]),
        "published": bool(row["published"]),
    }


def _load(survey_id: str) -> dict[str, Any]:
    payload = client.get(
        f"{_BASE}/get_survey",
        params={"surveyId": survey_id},
        not_found=f"Survey {survey_id!r} was not found in your library.",
    )
    return payload["result"]


def _save(draft: dict[str, Any], published: int) -> str:
    """saveDraft(): add or edit, plus the follow-up save a quiz needs for new choices."""
    url = f"{_BASE}/edit_survey" if draft["surveyId"] else f"{_BASE}/add_survey"
    saved = client.post(url, builder.request_body(draft, published))
    survey_id = str(saved["result"]["surveyId"])
    if builder.needs_answer_pass(draft):
        second = builder.draft_from_server(_load(survey_id))
        for wanted, stored in zip(draft["questions"], second["questions"]):
            stored["correctValues"] = wanted.get("correctValues") or []
        client.post(f"{_BASE}/edit_survey", builder.request_body(second, published))
    return survey_id


def _questions(
    inputs: list[SurveyQuestionInput], survey_type: int, previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not inputs:
        raise fail("questions cannot be empty: a survey always keeps at least one question.")
    return [
        builder.question_from_input(q, i + 1, survey_type, previous[i] if i < len(previous) else None)
        for i, q in enumerate(inputs)
    ]


def _require_survey_only(kind_type: int, **flags: Any) -> None:
    given = [name for name, value in flags.items() if value is not None]
    if given and kind_type != 4:
        raise fail(
            f"{', '.join(given)} can only be set on a survey; the builder does not offer "
            "them for polls and quizzes."
        )


def register_survey_tools(mcp: FastMCP) -> None:
    """Register survey library tools."""

    @mcp.tool(
        name="list_surveys",
        description=(
            "List the surveys, polls and quizzes in your library (deleted ones excluded), newest "
            "edit first. Each row has the 'survey_id' the other survey tools take, name, "
            "survey_type ('survey' | 'poll' | 'quiz'), status "
            "('open' | 'closed'), starred, published (false = draft), question_count. Filters: "
            "name (substring), survey_type, starred, status, draft."
        ),
        structured_output=True,
        annotations=ro("List Surveys"),
    )
    async def list_surveys(
        name: Annotated[str, Field(description="Name substring, case-insensitive.")] = "",
        survey_type: Annotated[SurveyKind | None, Field(description="Only this kind.")] = None,
        starred: Annotated[bool | None, Field(description="Only starred (true) / unstarred (false).")] = None,
        status: Annotated[Literal["open", "closed"] | None, Field(description="Only open or closed ones.")] = None,
        draft: Annotated[bool | None, Field(description="Only drafts (true) or published (false).")] = None,
        page: Annotated[int, Field(description="1-based page.", ge=1)] = 1,
        page_size: Annotated[int, Field(description="Rows per page (1-200).", ge=1, le=200)] = 50,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            body: dict[str, Any] = {
                "category": 2,
                "name": name.strip(),
                "sortColumn": 7,
                "sortAsc": False,
                "types": [builder.KIND_TO_TYPE[survey_type]] if survey_type else [],
                "pageSize": page_size,
                "page": page,
            }
            if starred is not None:
                body["starStatus"] = 1 if starred else 0
            if status is not None:
                body["status"] = 1 if status == "closed" else 0
            if draft is not None:
                body["published"] = 0 if draft else 1
            result = client.post(f"{_BASE}/new_list_survey", body)["result"]
            rows = [
                {
                    "survey_id": s["surveyId"],
                    "name": s["name"],
                    "survey_type": builder.TYPE_TO_KIND.get(s["type"], s["type"]),
                    "status": "closed" if s["status"] == 1 else "open",
                    "starred": s["starred"],
                    "published": s["published"],
                    "anonymous": s["anonymous"],
                    "question_count": s["questionCount"],
                    "response_count": s.get("responseCount", 0),
                    "last_edited": s.get("editTimeShow"),
                }
                for s in result["contents"]
            ]
            return {"total": result["total"], "page": result["page"], "page_size": result["pageSize"], "surveys": rows}

        return await run(_run)

    @mcp.tool(
        name="get_survey",
        description=(
            "Get one survey, poll or quiz with its settings and all questions: each question's "
            "text, type, required flag, choices and (for a quiz) correct answers. survey_id is "
            "the survey_id from list_surveys."
        ),
        structured_output=True,
        annotations=ro("Get Survey"),
    )
    async def get_survey(
        survey_id: Annotated[str, Field(description="survey_id from list_surveys.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_survey(survey_id)
            return builder.survey_view(_load(info["survey_id"]))

        return await run(_run)

    @mcp.tool(
        name="create_survey",
        description=(
            "Create a survey, poll or quiz in your library, as the survey builder does. name is "
            "required. survey_type: 'survey' (default), 'poll' or 'quiz' (a poll with correct "
            "answers). questions: at least one; when omitted the builder's starter question "
            "('Untitled question', single choice, 'Choice 1' / 'Choice 2') is kept. Question "
            "types: single_choice, multiple_choice, short_answer, long_answer, "
            "fill_in_the_blank. correct_answers are allowed only in a quiz and only on choice "
            "questions. Survey-only settings (rejected for polls/quizzes): numbered_questions, "
            "show_question_type, feedback_after_submission. Defaults follow the builder: a "
            "survey is anonymous with numbered questions and the standard thank-you text; a "
            "poll/quiz is not anonymous. background_color must be one of the theme swatches. "
            "save_as_draft=true stores it unpublished. Returns the stored survey."
        ),
        structured_output=True,
        annotations=additive("Create Survey"),
    )
    async def create_survey(
        name: Annotated[str, Field(description="Survey title (required).")],
        survey_type: Annotated[SurveyKind, Field(description="'survey', 'poll' or 'quiz'.")] = "survey",
        questions: Annotated[list[SurveyQuestionInput] | None, Field(description="Questions in order.")] = None,
        description: Annotated[str | None, Field(description="Description shown under the title.")] = None,
        internal_name: Annotated[str | None, Field(description="Internal name only you see.")] = None,
        anonymous: Annotated[bool | None, Field(description="Require answers to be anonymous.")] = None,
        numbered_questions: Annotated[bool | None, Field(description="Survey only: number the questions.")] = None,
        show_question_type: Annotated[bool | None, Field(description="Survey only: show each question's type.")] = None,
        feedback_after_submission: Annotated[str | None, Field(description="Survey only: text shown after submitting.")] = None,
        background_color: Annotated[str | None, Field(description="Theme swatch hex, e.g. '#93BAF5'; '' for none.")] = None,
        save_as_draft: Annotated[bool, Field(description="Save as draft instead of publishing.")] = False,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            title = name.strip()
            if not title:
                raise fail("name is required: the survey title cannot be empty.")
            if len(title) > 255:
                raise fail("name is too long (maximum 255 characters).")
            draft = builder.new_draft(survey_type, title)
            _require_survey_only(
                draft["type"],
                numbered_questions=numbered_questions,
                show_question_type=show_question_type,
                feedback_after_submission=feedback_after_submission,
            )
            if description is not None:
                draft["description"] = description
            if internal_name is not None:
                draft["internalName"] = internal_name.strip()
                draft["useInternalName"] = bool(internal_name.strip())
            if anonymous is not None:
                draft["anonymous"] = anonymous
            if numbered_questions is not None:
                draft["numberedQuestions"] = numbered_questions
            if show_question_type is not None:
                draft["showQuestionType"] = show_question_type
            if feedback_after_submission is not None:
                draft["feedbackAfterSubmission"] = feedback_after_submission
            if background_color is not None:
                draft["backgroundColor"] = builder.theme_color(background_color)
            if questions is None:
                draft["questions"] = [builder.default_question(1)]
            else:
                draft["questions"] = _questions(questions, draft["type"], [])
            survey_id = _save(draft, 0 if save_as_draft else 1)
            return builder.survey_view(_load(survey_id))

        return await run(_run)

    @mcp.tool(
        name="update_survey",
        description=(
            "Edit an existing survey, poll or quiz, as opening it in the builder and pressing "
            "Save does. Pass only what should change: name, description, internal_name, "
            "anonymous, background_color, survey-only settings (numbered_questions, "
            "show_question_type, feedback_after_submission), make_quiz (true turns a poll into a "
            "quiz, false a quiz back into a poll), and/or questions — which REPLACES the whole "
            "question list (read it first with get_survey). Like the builder's Save, this "
            "publishes the survey and re-opens it if it was closed; save_as_draft=true stores it "
            "as a draft instead. survey_id is the survey_id from list_surveys."
        ),
        structured_output=True,
        annotations=mutating("Update Survey"),
    )
    async def update_survey(
        survey_id: Annotated[str, Field(description="survey_id from list_surveys.")],
        name: Annotated[str | None, Field(description="New title (non-empty).")] = None,
        questions: Annotated[list[SurveyQuestionInput] | None, Field(description="Full replacement question list.")] = None,
        description: Annotated[str | None, Field(description="New description; '' clears it.")] = None,
        internal_name: Annotated[str | None, Field(description="New internal name; '' clears it.")] = None,
        anonymous: Annotated[bool | None, Field(description="Require answers to be anonymous.")] = None,
        numbered_questions: Annotated[bool | None, Field(description="Survey only.")] = None,
        show_question_type: Annotated[bool | None, Field(description="Survey only.")] = None,
        feedback_after_submission: Annotated[str | None, Field(description="Survey only.")] = None,
        background_color: Annotated[str | None, Field(description="Theme swatch hex; '' for none.")] = None,
        make_quiz: Annotated[bool | None, Field(description="Poll <-> quiz switch.")] = None,
        save_as_draft: Annotated[bool, Field(description="Save as draft instead of publishing.")] = False,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_survey(survey_id)
            draft = builder.draft_from_server(_load(info["survey_id"]))
            if make_quiz is not None:
                if draft["type"] == 4:
                    raise fail("make_quiz only applies to polls and quizzes, not to a survey.")
                draft["type"] = 3 if make_quiz else 2
            _require_survey_only(
                draft["type"],
                numbered_questions=numbered_questions,
                show_question_type=show_question_type,
                feedback_after_submission=feedback_after_submission,
            )
            if name is not None:
                title = name.strip()
                if not title:
                    raise fail("name cannot be empty.")
                if len(title) > 255:
                    raise fail("name is too long (maximum 255 characters).")
                draft["name"] = title
            if description is not None:
                draft["description"] = description
            if internal_name is not None:
                draft["internalName"] = internal_name.strip()
                draft["useInternalName"] = bool(internal_name.strip())
            if anonymous is not None:
                draft["anonymous"] = anonymous
            if numbered_questions is not None:
                draft["numberedQuestions"] = numbered_questions
            if show_question_type is not None:
                draft["showQuestionType"] = show_question_type
            if feedback_after_submission is not None:
                draft["feedbackAfterSubmission"] = feedback_after_submission
            if background_color is not None:
                draft["backgroundColor"] = builder.theme_color(background_color)
            if questions is not None:
                draft["questions"] = _questions(questions, draft["type"], draft["questions"])
            _save(draft, 0 if save_as_draft else 1)
            return builder.survey_view(_load(info["survey_id"]))

        return await run(_run)

    @mcp.tool(
        name="duplicate_survey",
        description=(
            "Duplicate a survey, poll or quiz with all its questions and choices ('Duplicate' in "
            "the row menu). The copy gets a new survey_id, the name '<original name> Copy', is "
            "open and unstarred; a quiz's correct answers are not carried over. Returns the copy."
        ),
        structured_output=True,
        annotations=additive("Duplicate Survey"),
    )
    async def duplicate_survey(
        survey_id: Annotated[str, Field(description="survey_id from list_surveys.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_survey(survey_id)
            created = client.post(f"{_BASE}/duplicate_survey", {"surveyId": info["survey_id"]})
            new_id = str(created["result"]["surveyId"])
            return {
                "duplicated_from": {"survey_id": info["survey_id"], "name": info["name"]},
                "copy": builder.survey_view(_load(new_id)),
            }

        return await run(_run)

    @mcp.tool(
        name="set_survey_starred",
        description=(
            "Star or unstar a survey, poll or quiz (the ☆/★ icon). starred=true marks it as a "
            "favourite, false removes the star. The app's star button is a toggle; this tool "
            "only presses it when the current state differs, so it is safe to repeat."
        ),
        structured_output=True,
        annotations=mutating("Set Survey Starred"),
    )
    async def set_survey_starred(
        survey_id: Annotated[str, Field(description="survey_id from list_surveys.")],
        starred: Annotated[bool, Field(description="true to star, false to unstar.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_survey(survey_id)
            changed = info["starred"] != starred
            if changed:
                client.post(f"{_BASE}/batch_star_survey", {"surveyIds": [info["survey_id"]]})
            return {"changed": changed, **resolve_survey(info["survey_id"])}

        return await run(_run)

    @mcp.tool(
        name="close_survey",
        description=(
            "Close a survey, poll or quiz so it stops accepting responses ('Close survey'). Its "
            "status changes from open (0) to closed (1). Saving it again with update_survey "
            "re-opens it."
        ),
        structured_output=True,
        annotations=mutating("Close Survey"),
    )
    async def close_survey(
        survey_id: Annotated[str, Field(description="survey_id from list_surveys.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_survey(survey_id)
            client.post(f"{_BASE}/close_survey", {"surveyId": info["survey_id"]})
            return resolve_survey(info["survey_id"])

        return await run(_run)

    @mcp.tool(
        name="delete_surveys",
        description=(
            "Delete one or more surveys, polls or quizzes from your library. This is a soft "
            "delete (deleted_at is set); the app offers no way to restore them. survey_ids are "
            "the survey_id values from list_surveys. Fails without deleting anything if any id "
            "is unknown."
        ),
        structured_output=True,
        annotations=mutating("Delete Surveys"),
    )
    async def delete_surveys(
        survey_ids: Annotated[list[str], Field(description="survey_id values of the surveys to delete.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            targets = [resolve_survey(ref) for ref in survey_ids]
            result = client.post(
                f"{_BASE}/batch_delete_survey",
                {"surveyIds": [t["survey_id"] for t in targets], "deleteResults": False},
            )
            done = set(result["result"]["surveyIds"])
            return {
                "deleted_count": len(done),
                "deleted": [
                    {"survey_id": t["survey_id"], "name": t["name"]}
                    for t in targets if t["survey_id"] in done
                ],
            }

        return await run(_run)
