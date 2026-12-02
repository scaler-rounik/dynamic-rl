"""The survey / poll / quiz builder, reproduced as data.

The builder page keeps a draft in the browser and posts one Zoom-style body to
``/api/rest/user/survey/add_survey`` or ``…/edit_survey``. These helpers build that same body
(``SurveyBuilder/save.ts``), read a stored survey back into a draft (``load.ts``), and wrap the
description in the ZoomDocs envelope (``zoomDocs.ts``) so stored rows look exactly like the UI's.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from zoom_mcp.superset_tools._common import fail

SurveyKind = Literal["survey", "poll", "quiz"]
QuestionKind = Literal[
    "single_choice", "multiple_choice", "short_answer", "long_answer", "fill_in_the_blank"
]

KIND_TO_TYPE = {"poll": 2, "quiz": 3, "survey": 4}
TYPE_TO_KIND = {v: k for k, v in KIND_TO_TYPE.items()}
QUESTION_TO_TYPE = {
    "single_choice": 0,
    "multiple_choice": 1,
    "short_answer": 4,
    "long_answer": 5,
    "fill_in_the_blank": 6,
}
TYPE_TO_QUESTION = {v: k for k, v in QUESTION_TO_TYPE.items()}

DEFAULT_FEEDBACK = (
    "Thank you so much for taking the time to complete the survey, your feedback really makes "
    "a difference."
)
THEME_COLORS = [
    "#FFFFFF", "#93BAF5", "#BBF3CE", "#ACECEC", "#D6C2EC",
    "#FDF0B4", "#F5BA7E", "#7CC595", "#EEA8BB", "#9F9BAC",
]
_BLANK_RE = re.compile(r"<blank\s+\d+>", re.I)


class SurveyQuestionInput(BaseModel):
    """One question of a survey, poll or quiz."""

    name: str = Field(description="Question text.")
    type: QuestionKind = Field(
        default="single_choice",
        description=(
            "single_choice, multiple_choice, short_answer, long_answer or fill_in_the_blank."
        ),
    )
    required: bool = Field(default=False, description="Respondents must answer it.")
    choices: list[str] | None = Field(
        default=None,
        description=(
            "Choice texts for single/multiple choice (default 'Choice 1', 'Choice 2'); for "
            "fill_in_the_blank the answer of each blank (default one blank, 'Answer 1')."
        ),
    )
    correct_answers: list[str] | None = Field(
        default=None,
        description=(
            "Quiz only: the choice text(s) that are correct. One for single_choice, one or more "
            "for multiple_choice."
        ),
    )
    show_as_dropdown: bool = Field(default=False, description="single_choice only.")
    create_breakout_rooms: bool = Field(
        default=False, description="Poll/quiz choice questions only: 'Create breakout rooms'."
    )
    min_characters: int | None = Field(default=None, ge=0, description="short/long answer; default 1.")
    max_characters: int | None = Field(default=None, ge=1, description="short/long answer; default 200.")


# ── description envelope (zoomDocs.ts) ───────────────────────────────────────
def wrap_description(text: str) -> str:
    if not text:
        return ""
    envelope = {
        "type": "ZoomDocs",
        "version": "1.0.0",
        "data": {
            "type": "Page",
            "children": [
                {"type": "Paragraph", "content": [{"data": line}]} for line in text.split("\n")
            ],
        },
    }
    # JSON.stringify: no spaces, non-ASCII left as-is.
    return json.dumps(envelope, separators=(",", ":"), ensure_ascii=False)


def extract_description(raw: str | None) -> str:
    if not raw:
        return ""
    if not raw.lstrip().startswith("{"):
        return raw
    try:
        parsed = json.loads(raw)
    except ValueError:
        return raw
    if not isinstance(parsed, dict) or parsed.get("type") != "ZoomDocs":
        return raw
    children = (parsed.get("data") or {}).get("children")
    if not isinstance(children, list) or not children:
        return raw
    return "\n".join(
        "".join(str(c.get("data") or "") for c in (p.get("content") or [])) for p in children
    )


# ── drafts ───────────────────────────────────────────────────────────────────
def new_draft(kind: SurveyKind, name: str) -> dict[str, Any]:
    """newDraft(): defaults depend on whether it is a survey or a poll/quiz."""
    is_survey = kind == "survey"
    return {
        "surveyId": "",
        "name": name,
        "internalName": "",
        "useInternalName": False,
        "description": "",
        "type": KIND_TO_TYPE[kind],
        "anonymous": is_survey,
        "numberedQuestions": True,
        "showQuestionType": not is_survey,
        "feedbackAfterSubmission": DEFAULT_FEEDBACK if is_survey else "",
        "backgroundColor": "",
        "questions": [],
    }


def draft_from_server(survey: dict[str, Any]) -> dict[str, Any]:
    """loadDraft(): GET get_survey result -> editable draft."""
    kind = survey.get("type")
    questions = []
    for q in sorted(survey.get("questions") or [], key=lambda item: item.get("order", 0)):
        opts = q.get("question_options") or {}
        q_type = q.get("type") if q.get("type") in TYPE_TO_QUESTION else 0
        choices = [
            {"id": c.get("id") or "", "value": c.get("value") or "", "order": c.get("order"), "weight": c.get("weight") or 0}
            for c in opts.get("possibleAnswers") or []
        ]
        questions.append(
            {
                "question_id": q.get("question_id") or "",
                "name": q.get("name") or "",
                "type": q_type,
                "order": q.get("order"),
                "required": bool(opts.get("required")),
                "showAsDropdown": bool(opts.get("showAsDropdown")),
                "addWeightToChoices": bool(opts.get("addWeightToChoices")),
                "supportBO": bool(opts.get("supportBO")),
                "minCharacter": opts.get("minCharacter") or 0,
                "maxCharacter": opts.get("maxCharacter") or 0,
                "caseSensitive": bool(opts.get("caseSensitive")),
                "choices": choices,
                "correctIds": [r.get("id") for r in (opts.get("rightAnswers") or []) if r.get("id")],
                "correctValues": [],
            }
        )
    return {
        "surveyId": survey.get("surveyId") or "",
        "name": survey.get("name") or "",
        "internalName": survey.get("internalName") or "",
        "useInternalName": bool(survey.get("internalName")),
        "description": extract_description(survey.get("description")),
        "type": kind if kind in (2, 3, 4) else 4,
        "anonymous": bool(survey.get("anonymous")),
        "numberedQuestions": bool(survey.get("numberedQuestions")),
        "showQuestionType": bool(survey.get("showQuestionType")),
        "feedbackAfterSubmission": survey.get("feedbackAfterSubmission") or "",
        "backgroundColor": (survey.get("backgroundColor") or {}).get("selectedColor") or "",
        "questions": questions,
    }


def question_from_input(
    q: SurveyQuestionInput, order: int, survey_type: int, previous: dict[str, Any] | None
) -> dict[str, Any]:
    """Build one draft question the way the question card would leave it."""
    q_type = QUESTION_TO_TYPE[q.type]
    is_choice = q_type in (0, 1)
    is_text = q_type in (4, 5)
    is_fill = q_type == 6
    is_poll_or_quiz = survey_type in (2, 3)
    name = q.name.strip()
    if not name:
        raise fail(f"questions[{order - 1}].name cannot be empty.")

    values = [c.strip() for c in (q.choices or [])]
    if any(not v for v in values):
        raise fail(f"questions[{order - 1}].choices contains an empty text.")
    if is_choice:
        if not values:
            values = ["Choice 1", "Choice 2"]
        if len(set(values)) != len(values):
            raise fail(f"questions[{order - 1}].choices must be distinct.")
    elif is_fill:
        if not values:
            values = ["Answer 1"]
        if not _BLANK_RE.search(name):
            name = name + "".join(f"<blank {i}>" for i in range(1, len(values) + 1))
    elif values:
        raise fail(
            f"questions[{order - 1}].choices is not allowed for a {q.type} question."
        )

    if q.show_as_dropdown and q_type != 0:
        raise fail(f"questions[{order - 1}].show_as_dropdown is only for single_choice questions.")
    if q.create_breakout_rooms and not (is_choice and is_poll_or_quiz):
        raise fail(
            f"questions[{order - 1}].create_breakout_rooms is only for choice questions of a "
            "poll or quiz."
        )
    min_chars = max_chars = 0
    if is_text:
        min_chars = 1 if q.min_characters is None else q.min_characters
        max_chars = 200 if q.max_characters is None else q.max_characters
        if max_chars < min_chars:
            raise fail(
                f"questions[{order - 1}]: max_characters ({max_chars}) is below min_characters "
                f"({min_chars})."
            )
    elif q.min_characters is not None or q.max_characters is not None:
        raise fail(
            f"questions[{order - 1}]: min/max_characters apply to short_answer and long_answer only."
        )

    correct = [c.strip() for c in (q.correct_answers or [])]
    if correct:
        if survey_type != 3:
            raise fail(
                f"questions[{order - 1}].correct_answers is only allowed in a quiz "
                "(survey_type='quiz')."
            )
        if not is_choice:
            raise fail(
                f"questions[{order - 1}].correct_answers: a correct answer can only be set on "
                "single_choice and multiple_choice questions."
            )
        missing = [c for c in correct if c not in values]
        if missing:
            raise fail(
                f"questions[{order - 1}].correct_answers {missing} are not among its choices "
                f"{values}."
            )
        if q_type == 0 and len(correct) > 1:
            raise fail(
                f"questions[{order - 1}].correct_answers: a single_choice question has exactly "
                "one correct answer."
            )

    # Editing in place keeps the ids of the question / choices that were already there.
    same_shape = previous is not None and previous.get("type") == q_type
    old_choices = previous.get("choices", []) if same_shape and previous else []
    choices = [
        {
            "id": old_choices[i]["id"] if i < len(old_choices) else "",
            "value": value,
            "order": i + 1,
            "weight": 0,
        }
        for i, value in enumerate(values)
    ]
    return {
        "question_id": previous.get("question_id", "") if same_shape and previous else "",
        "name": name,
        "type": q_type,
        "order": order,
        "required": q.required,
        "showAsDropdown": q.show_as_dropdown,
        "addWeightToChoices": False,
        "supportBO": q.create_breakout_rooms,
        "minCharacter": min_chars,
        "maxCharacter": max_chars,
        "caseSensitive": False,
        "choices": choices,
        "correctIds": [],
        "correctValues": correct,
    }


def default_question(order: int) -> dict[str, Any]:
    """emptyQuestion(): what a brand-new draft starts with."""
    return question_from_input(SurveyQuestionInput(name="Untitled question"), order, 4, None)


def needs_answer_pass(draft: dict[str, Any]) -> bool:
    """True when a quiz has correct answers pointing at choices that have no id yet.

    The builder sends ``rightAnswers`` by choice id, and the backend drops entries without one,
    so a correct answer on a brand-new choice only sticks on the save AFTER the choice exists.
    """
    if draft["type"] != 3:
        return False
    for q in draft["questions"]:
        wanted = set(q.get("correctValues") or [])
        if any(c["value"] in wanted and not c["id"] for c in q["choices"]):
            return True
    return False


def request_body(draft: dict[str, Any], published: int) -> dict[str, Any]:
    """toRequestBody(): the exact body the builder posts."""
    is_quiz = draft["type"] == 3
    questions = []
    for q in draft["questions"]:
        right_answers = None
        if is_quiz:
            wanted_values = set(q.get("correctValues") or [])
            wanted_ids = set(q.get("correctIds") or [])
            right_answers = [
                {"id": c["id"], "order": c["order"] or idx + 1}
                for idx, c in enumerate(q["choices"])
                if c["value"] in wanted_values or (c["id"] and c["id"] in wanted_ids)
            ]
        questions.append(
            {
                "question_id": q["question_id"],
                "name": q["name"],
                "type": q["type"],
                "order": q["order"],
                "survey_id": draft["surveyId"],
                "question_options": {
                    "imageData": {"imageDescription": "", "name": "", "ownerId": "", "size": "", "zoomFileId": ""},
                    "voiceData": {"assetId": ""},
                    "questionSubName": "",
                    "questionTips": "",
                    "required": q["required"],
                    "possibleAnswers": [
                        {"id": c["id"], "value": c["value"], "label": "", "order": c["order"], "weight": c["weight"]}
                        for c in q["choices"]
                    ],
                    "showAsDropdown": q["showAsDropdown"],
                    "addWeightToChoices": q["addWeightToChoices"],
                    "supportBO": q["supportBO"],
                    "minCheck": 0,
                    "maxCheck": 0,
                    "minCharacter": q["minCharacter"],
                    "maxCharacter": q["maxCharacter"],
                    "caseSensitive": q["caseSensitive"],
                    "rightAnswers": right_answers,
                },
            }
        )
    return {
        "survey": {
            "published": published,
            "surveyId": draft["surveyId"],
            "name": draft["name"] or "Untitled",
            "internalName": draft["internalName"] if draft["useInternalName"] else "",
            "description": wrap_description(draft["description"]),
            "anonymous": draft["anonymous"],
            "numberedQuestions": draft["numberedQuestions"],
            "showQuestionType": draft["showQuestionType"],
            "feedbackAfterSubmission": draft["feedbackAfterSubmission"],
            "backgroundColor": {"selectedColor": draft["backgroundColor"], "customizeColors": []},
            "questions": questions,
            "questionCount": len(questions),
            "meetingDefaultSurvey": False,
            "webinarDefaultSurvey": False,
            "type": draft["type"],
            "status": 0,
        }
    }


def theme_color(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    for color in THEME_COLORS:
        if color.lower() == text.lower():
            return color
    raise fail(
        f"background_color {value!r} is not one of the theme swatches: {', '.join(THEME_COLORS)} "
        "(or '' for none)."
    )


def survey_view(survey: dict[str, Any]) -> dict[str, Any]:
    """Readable projection of a GET get_survey result."""
    questions = []
    for q in sorted(survey.get("questions") or [], key=lambda item: item.get("order", 0)):
        opts = q.get("question_options") or {}
        answers = sorted(opts.get("possibleAnswers") or [], key=lambda a: a.get("order", 0))
        right = {r.get("id") for r in (opts.get("rightAnswers") or [])}
        questions.append(
            {
                "question_id": q.get("question_id"),
                "order": q.get("order"),
                "name": q.get("name"),
                "type": TYPE_TO_QUESTION.get(q.get("type"), q.get("type")),
                "required": bool(opts.get("required")),
                "show_as_dropdown": bool(opts.get("showAsDropdown")),
                "create_breakout_rooms": bool(opts.get("supportBO")),
                "min_characters": opts.get("minCharacter"),
                "max_characters": opts.get("maxCharacter"),
                "choices": [{"id": a.get("id"), "text": a.get("value")} for a in answers],
                "correct_answers": [a.get("value") for a in answers if a.get("id") in right],
            }
        )
    return {
        "survey_id": survey.get("surveyId"),
        "name": survey.get("name"),
        "survey_type": TYPE_TO_KIND.get(survey.get("type"), survey.get("type")),
        "status": "closed" if survey.get("status") == 1 else "open",
        "published": bool(survey.get("published")),
        "starred": bool(survey.get("starred")),
        "anonymous": bool(survey.get("anonymous")),
        "internal_name": survey.get("internalName"),
        "description": extract_description(survey.get("description")),
        "numbered_questions": bool(survey.get("numberedQuestions")),
        "show_question_type": bool(survey.get("showQuestionType")),
        "feedback_after_submission": survey.get("feedbackAfterSubmission"),
        "background_color": (survey.get("backgroundColor") or {}).get("selectedColor") or "",
        "question_count": len(questions),
        "questions": questions,
    }
