"""seed_surveys

Revision ID: seed_surveys_001
Revises: add_surveys_001
Create Date: 2026-05-04 10:10:00.000000

Seeds a realistic survey library for the default user covering all three
content types Zoom supports:

- 5 Polls (type=2)  — quick, single/multi choice, in-meeting friendly
- 3 Quizzes (type=3) — questions with correct answers populated
- 3 Surveys (type=4) — longer, mixed question types, anonymous/branded

Question type integers mirror Zoom's wire format:
  0 = single choice, 1 = multiple choice, 4 = short answer,
  5 = long answer, 6 = fill in the blank

Idempotent via INSERT OR IGNORE on the unique survey_id / question_id /
choice_id constraints.
"""

from __future__ import annotations

import json
from typing import Any, Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_surveys_001"
down_revision: Union[str, None] = "add_surveys_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _zoom_doc(paragraphs: list[str]) -> str:
    """Builder for Zoom's rich-text description JSON blob."""
    return json.dumps(
        {
            "type": "ZoomDocs",
            "version": "1.0.0",
            "data": {
                "type": "Page",
                "children": [
                    {
                        "type": "Paragraph",
                        "content": [{"data": p}],
                    }
                    for p in paragraphs
                ],
            },
        }
    )


# Each survey describes itself + its questions + per-question choices and
# (for quizzes) the choice ids that count as the correct answer.
_SURVEYS: list[dict[str, Any]] = [
    # ---------------------------------------------------------------- Polls
    {
        "survey_id": "pl-team-lunch-friday-001",
        "name": "Friday team lunch — pick the spot",
        "type": 2,
        "starred": 1,
        "created_at": "2026-05-01 09:15:00",
        "updated_at": "2026-05-03 11:42:00",
        "questions": [
            {
                "question_id": "pl-lunch-q1",
                "name": "Where should we order Friday lunch from?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("pl-lunch-c1", "Sushi Hiroshi", 1),
                    ("pl-lunch-c2", "Taco Libre", 2),
                    ("pl-lunch-c3", "The Greek Kitchen", 3),
                    ("pl-lunch-c4", "Burger Republic", 4),
                    ("pl-lunch-c5", "Build-your-own salad bar", 5),
                ],
            }
        ],
    },
    {
        "survey_id": "pl-roadmap-vote-001",
        "name": "Q3 roadmap — top features to prioritize",
        "type": 2,
        "created_at": "2026-04-29 14:05:00",
        "updated_at": "2026-04-29 14:20:00",
        "questions": [
            {
                "question_id": "pl-roadmap-q1",
                "name": "Which features should ship first next quarter? (pick up to 3)",
                "type": 1,
                "order": 1,
                "required": 1,
                "min_check": 1,
                "max_check": 3,
                "choices": [
                    ("pl-roadmap-c1", "SSO via Okta and Azure AD", 1),
                    ("pl-roadmap-c2", "Mobile push notifications", 2),
                    ("pl-roadmap-c3", "Granular role-based access control", 3),
                    ("pl-roadmap-c4", "Public REST API and webhooks", 4),
                    ("pl-roadmap-c5", "Audit log export to S3", 5),
                    ("pl-roadmap-c6", "Bulk import from CSV", 6),
                ],
            }
        ],
    },
    {
        "survey_id": "pl-retro-mood-001",
        "name": "Sprint retro — how did the sprint feel?",
        "type": 2,
        "created_at": "2026-04-26 17:30:00",
        "updated_at": "2026-04-26 17:30:00",
        "questions": [
            {
                "question_id": "pl-retro-q1",
                "name": "Overall, how did this sprint go for you?",
                "type": 0,
                "order": 1,
                "required": 0,
                "choices": [
                    ("pl-retro-c1", "Great — flow state most days", 1),
                    ("pl-retro-c2", "Good — minor blockers", 2),
                    ("pl-retro-c3", "Mixed — productive but stressful", 3),
                    ("pl-retro-c4", "Rough — too many context switches", 4),
                ],
            }
        ],
    },
    {
        "survey_id": "pl-allhands-topic-001",
        "name": "All-hands deep dive — what should we cover?",
        "type": 2,
        "created_at": "2026-04-22 10:00:00",
        "updated_at": "2026-04-28 16:18:00",
        "questions": [
            {
                "question_id": "pl-allhands-q1",
                "name": "Pick the topic you'd most like a deep dive on next month",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("pl-allhands-c1", "How pricing decisions get made", 1),
                    ("pl-allhands-c2", "Engineering architecture overview", 2),
                    ("pl-allhands-c3", "Customer support trends and themes", 3),
                    ("pl-allhands-c4", "Hiring plan for the next two quarters", 4),
                    ("pl-allhands-c5", "Competitive landscape walkthrough", 5),
                ],
            }
        ],
    },
    {
        "survey_id": "pl-office-days-001",
        "name": "Office days — preferred schedule",
        "type": 2,
        "starred": 1,
        "created_at": "2026-04-18 08:45:00",
        "updated_at": "2026-04-18 08:45:00",
        "questions": [
            {
                "question_id": "pl-office-q1",
                "name": "Which two days do you prefer to be in the office?",
                "type": 1,
                "order": 1,
                "required": 1,
                "min_check": 2,
                "max_check": 2,
                "choices": [
                    ("pl-office-c1", "Monday", 1),
                    ("pl-office-c2", "Tuesday", 2),
                    ("pl-office-c3", "Wednesday", 3),
                    ("pl-office-c4", "Thursday", 4),
                    ("pl-office-c5", "Friday", 5),
                ],
            }
        ],
    },
    # -------------------------------------------------------------- Quizzes
    {
        "survey_id": "qz-security-onboarding-001",
        "name": "Onboarding — security awareness check",
        "internal_name": "sec-awareness-2026-Q2",
        "description": _zoom_doc(
            [
                "Required for all new hires within their first two weeks.",
                "Five questions, ~3 minutes. You need 4/5 to pass.",
            ]
        ),
        "type": 3,
        "starred": 1,
        "created_at": "2026-04-15 09:00:00",
        "updated_at": "2026-05-02 12:15:00",
        "questions": [
            {
                "question_id": "qz-sec-q1",
                "name": "An email asks you to reset your password by clicking a link. The sender is 'it-support@compány.com'. What's the right move?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("qz-sec-q1-c1", "Click the link — it's from IT", 1),
                    ("qz-sec-q1-c2", "Reply asking IT to confirm", 2),
                    ("qz-sec-q1-c3", "Report it as phishing and ignore the link", 3),
                    ("qz-sec-q1-c4", "Forward to the whole team as a warning", 4),
                ],
                "correct": ["qz-sec-q1-c3"],
            },
            {
                "question_id": "qz-sec-q2",
                "name": "Which of these are signs of a phishing attempt? (select all that apply)",
                "type": 1,
                "order": 2,
                "required": 1,
                "min_check": 1,
                "choices": [
                    ("qz-sec-q2-c1", "Urgent or threatening language", 1),
                    ("qz-sec-q2-c2", "Sender domain misspelled by one character", 2),
                    ("qz-sec-q2-c3", "Asks you to share credentials over email", 3),
                    ("qz-sec-q2-c4", "Has the company logo in the signature", 4),
                ],
                "correct": ["qz-sec-q2-c1", "qz-sec-q2-c2", "qz-sec-q2-c3"],
            },
            {
                "question_id": "qz-sec-q3",
                "name": "Where should production database credentials be stored?",
                "type": 0,
                "order": 3,
                "required": 1,
                "choices": [
                    ("qz-sec-q3-c1", "In a .env file committed to the repo", 1),
                    ("qz-sec-q3-c2", "Pinned in the team's chat channel", 2),
                    ("qz-sec-q3-c3", "In the company's secrets manager", 3),
                    ("qz-sec-q3-c4", "In a shared password-protected spreadsheet", 4),
                ],
                "correct": ["qz-sec-q3-c3"],
            },
            {
                "question_id": "qz-sec-q4",
                "name": "Name the protocol you should always require for company web apps.",
                "type": 6,
                "order": 4,
                "required": 1,
                "min_character": 4,
                "max_character": 16,
                "case_sensitive": 0,
                "choices": [
                    ("qz-sec-q4-c1", "HTTPS", 1),
                ],
                "correct": ["qz-sec-q4-c1"],
            },
            {
                "question_id": "qz-sec-q5",
                "name": "If you suspect your laptop has been compromised, what's the first thing to do?",
                "type": 0,
                "order": 5,
                "required": 1,
                "choices": [
                    ("qz-sec-q5-c1", "Run a virus scan and continue working", 1),
                    ("qz-sec-q5-c2", "Disconnect from the network and contact IT immediately", 2),
                    ("qz-sec-q5-c3", "Restart the laptop and hope for the best", 3),
                    ("qz-sec-q5-c4", "Delete suspicious files yourself", 4),
                ],
                "correct": ["qz-sec-q5-c2"],
            },
        ],
    },
    {
        "survey_id": "qz-product-knowledge-001",
        "name": "Product knowledge refresher",
        "internal_name": "pk-refresher-may",
        "description": _zoom_doc(
            ["Quick check before the customer roadshow next week."]
        ),
        "type": 3,
        "created_at": "2026-04-20 13:30:00",
        "updated_at": "2026-04-30 09:10:00",
        "questions": [
            {
                "question_id": "qz-prod-q1",
                "name": "What's the maximum file size on the Pro plan?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("qz-prod-q1-c1", "100 MB", 1),
                    ("qz-prod-q1-c2", "500 MB", 2),
                    ("qz-prod-q1-c3", "1 GB", 3),
                    ("qz-prod-q1-c4", "5 GB", 4),
                ],
                "correct": ["qz-prod-q1-c3"],
            },
            {
                "question_id": "qz-prod-q2",
                "name": "Which integrations are bundled with every paid tier? (select all)",
                "type": 1,
                "order": 2,
                "required": 1,
                "choices": [
                    ("qz-prod-q2-c1", "Slack", 1),
                    ("qz-prod-q2-c2", "Google Calendar", 2),
                    ("qz-prod-q2-c3", "Salesforce", 3),
                    ("qz-prod-q2-c4", "Microsoft Teams", 4),
                ],
                "correct": ["qz-prod-q2-c1", "qz-prod-q2-c2", "qz-prod-q2-c4"],
            },
            {
                "question_id": "qz-prod-q3",
                "name": "Customer asks how long recordings are retained on Business plan. Answer in your own words.",
                "type": 4,
                "order": 3,
                "required": 0,
                "min_character": 0,
                "max_character": 200,
                "choices": [],
                "correct": [],
            },
            {
                "question_id": "qz-prod-q4",
                "name": "Single sign-on is available starting at which plan?",
                "type": 0,
                "order": 4,
                "required": 1,
                "choices": [
                    ("qz-prod-q4-c1", "Free", 1),
                    ("qz-prod-q4-c2", "Pro", 2),
                    ("qz-prod-q4-c3", "Business", 3),
                    ("qz-prod-q4-c4", "Enterprise", 4),
                ],
                "correct": ["qz-prod-q4-c3"],
            },
        ],
    },
    {
        "survey_id": "qz-js-fundamentals-001",
        "name": "JavaScript fundamentals — quick check",
        "type": 3,
        "created_at": "2026-04-10 11:00:00",
        "updated_at": "2026-04-10 11:00:00",
        "questions": [
            {
                "question_id": "qz-js-q1",
                "name": "What does `typeof null` evaluate to in JavaScript?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("qz-js-q1-c1", "\"null\"", 1),
                    ("qz-js-q1-c2", "\"object\"", 2),
                    ("qz-js-q1-c3", "\"undefined\"", 3),
                    ("qz-js-q1-c4", "Throws a TypeError", 4),
                ],
                "correct": ["qz-js-q1-c2"],
            },
            {
                "question_id": "qz-js-q2",
                "name": "Which statements about `const` are correct? (select all)",
                "type": 1,
                "order": 2,
                "required": 1,
                "choices": [
                    ("qz-js-q2-c1", "The binding cannot be reassigned", 1),
                    ("qz-js-q2-c2", "It freezes the value deeply", 2),
                    ("qz-js-q2-c3", "It is block scoped", 3),
                    ("qz-js-q2-c4", "It must be initialized at declaration", 4),
                ],
                "correct": ["qz-js-q2-c1", "qz-js-q2-c3", "qz-js-q2-c4"],
            },
            {
                "question_id": "qz-js-q3",
                "name": "Name the array method that returns a new array with elements transformed by a callback.",
                "type": 6,
                "order": 3,
                "required": 1,
                "min_character": 3,
                "max_character": 8,
                "case_sensitive": 0,
                "choices": [
                    ("qz-js-q3-c1", "map", 1),
                ],
                "correct": ["qz-js-q3-c1"],
            },
        ],
    },
    # -------------------------------------------------------------- Surveys
    {
        "survey_id": "sv-q2-engagement-001",
        "name": "Q2 employee engagement survey",
        "internal_name": "engagement-2026-Q2",
        "description": _zoom_doc(
            [
                "Your responses are anonymous and reviewed quarterly by the leadership team.",
                "Estimated time: 5 minutes. Thanks for taking the time.",
            ]
        ),
        "type": 4,
        "anonymous": 1,
        "starred": 1,
        "show_question_type": 1,
        "background_color": "#0E72ED",
        "feedback_after_submission": "Thanks — your feedback shapes the next quarter's plan.",
        "created_at": "2026-04-05 09:00:00",
        "updated_at": "2026-05-02 16:55:00",
        "questions": [
            {
                "question_id": "sv-eng-q1",
                "name": "How likely are you to recommend working here to a friend?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("sv-eng-q1-c1", "Extremely likely", 1),
                    ("sv-eng-q1-c2", "Likely", 2),
                    ("sv-eng-q1-c3", "Neutral", 3),
                    ("sv-eng-q1-c4", "Unlikely", 4),
                    ("sv-eng-q1-c5", "Extremely unlikely", 5),
                ],
            },
            {
                "question_id": "sv-eng-q2",
                "name": "Which of these describe your experience over the last quarter? (select all that apply)",
                "type": 1,
                "order": 2,
                "required": 0,
                "choices": [
                    ("sv-eng-q2-c1", "I had clear goals and priorities", 1),
                    ("sv-eng-q2-c2", "I felt supported by my manager", 2),
                    ("sv-eng-q2-c3", "I had opportunities to grow my skills", 3),
                    ("sv-eng-q2-c4", "Workload was sustainable", 4),
                    ("sv-eng-q2-c5", "I felt recognized for my contributions", 5),
                ],
            },
            {
                "question_id": "sv-eng-q3",
                "name": "What's one thing leadership should start, stop, or continue doing?",
                "type": 5,
                "order": 3,
                "required": 0,
                "min_character": 0,
                "max_character": 1000,
                "choices": [],
            },
            {
                "question_id": "sv-eng-q4",
                "name": "How would you rate cross-team collaboration?",
                "type": 0,
                "order": 4,
                "required": 1,
                "show_as_dropdown": 1,
                "choices": [
                    ("sv-eng-q4-c1", "Excellent", 1),
                    ("sv-eng-q4-c2", "Good", 2),
                    ("sv-eng-q4-c3", "Fair", 3),
                    ("sv-eng-q4-c4", "Needs work", 4),
                ],
            },
            {
                "question_id": "sv-eng-q5",
                "name": "Anything else you'd like to share?",
                "type": 5,
                "order": 5,
                "required": 0,
                "min_character": 0,
                "max_character": 2000,
                "choices": [],
            },
        ],
    },
    {
        "survey_id": "sv-customer-discovery-001",
        "name": "Customer discovery — beta program intake",
        "internal_name": "beta-intake-may",
        "description": _zoom_doc(
            [
                "Help us tailor the beta to your team's workflow.",
                "We'll follow up within two business days.",
            ]
        ),
        "type": 4,
        "created_at": "2026-04-12 11:30:00",
        "updated_at": "2026-04-25 10:00:00",
        "questions": [
            {
                "question_id": "sv-cd-q1",
                "name": "What's your team size?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("sv-cd-q1-c1", "1–10", 1),
                    ("sv-cd-q1-c2", "11–50", 2),
                    ("sv-cd-q1-c3", "51–200", 3),
                    ("sv-cd-q1-c4", "201–1000", 4),
                    ("sv-cd-q1-c5", "1000+", 5),
                ],
            },
            {
                "question_id": "sv-cd-q2",
                "name": "Which tools is the workflow currently spread across? (pick all that apply)",
                "type": 1,
                "order": 2,
                "required": 1,
                "choices": [
                    ("sv-cd-q2-c1", "Email", 1),
                    ("sv-cd-q2-c2", "Slack or Teams", 2),
                    ("sv-cd-q2-c3", "Google Docs / Notion", 3),
                    ("sv-cd-q2-c4", "Spreadsheets", 4),
                    ("sv-cd-q2-c5", "A dedicated SaaS tool", 5),
                    ("sv-cd-q2-c6", "An internal homegrown system", 6),
                ],
            },
            {
                "question_id": "sv-cd-q3",
                "name": "What's the single biggest pain point with the current setup?",
                "type": 5,
                "order": 3,
                "required": 1,
                "min_character": 10,
                "max_character": 800,
                "choices": [],
            },
            {
                "question_id": "sv-cd-q4",
                "name": "What would success look like 90 days into the beta?",
                "type": 5,
                "order": 4,
                "required": 0,
                "min_character": 0,
                "max_character": 800,
                "choices": [],
            },
            {
                "question_id": "sv-cd-q5",
                "name": "Best email to reach you at",
                "type": 4,
                "order": 5,
                "required": 1,
                "min_character": 5,
                "max_character": 120,
                "choices": [],
            },
        ],
    },
    {
        "survey_id": "sv-workshop-feedback-001",
        "name": "Workshop feedback — design systems session",
        "internal_name": "ws-feedback-2026-04",
        "description": _zoom_doc(
            ["Three quick questions about today's session."]
        ),
        "type": 4,
        "anonymous": 1,
        "background_color": "#FF7A00",
        "created_at": "2026-04-28 16:00:00",
        "updated_at": "2026-04-28 16:00:00",
        "questions": [
            {
                "question_id": "sv-ws-q1",
                "name": "How would you rate the session overall?",
                "type": 0,
                "order": 1,
                "required": 1,
                "choices": [
                    ("sv-ws-q1-c1", "5 — outstanding", 1),
                    ("sv-ws-q1-c2", "4 — good", 2),
                    ("sv-ws-q1-c3", "3 — average", 3),
                    ("sv-ws-q1-c4", "2 — below expectations", 4),
                    ("sv-ws-q1-c5", "1 — disappointing", 5),
                ],
            },
            {
                "question_id": "sv-ws-q2",
                "name": "What was the most useful takeaway?",
                "type": 4,
                "order": 2,
                "required": 0,
                "min_character": 0,
                "max_character": 240,
                "choices": [],
            },
            {
                "question_id": "sv-ws-q3",
                "name": "What would you change for next time?",
                "type": 5,
                "order": 3,
                "required": 0,
                "min_character": 0,
                "max_character": 800,
                "choices": [],
            },
        ],
    },
]


def upgrade() -> None:
    conn = op.get_bind()
    for s in _SURVEYS:
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO surveys (
                    survey_id, host_id, name, internal_name, description,
                    type, status, anonymous, numbered_questions, show_question_type,
                    feedback_after_submission, published, starred,
                    background_color, header_image_url, main_language,
                    created_at, updated_at
                ) VALUES (
                    :survey_id, 1, :name, :internal_name, :description,
                    :type, 0, :anonymous, 1, :show_question_type,
                    :feedback_after_submission, 1, :starred,
                    :background_color, '', 'en-US',
                    :created, :updated
                )
                """
            ),
            {
                "survey_id": s["survey_id"],
                "name": s["name"],
                "internal_name": s.get("internal_name", ""),
                "description": s.get("description", ""),
                "type": s["type"],
                "anonymous": s.get("anonymous", 0),
                "show_question_type": s.get("show_question_type", 0),
                "feedback_after_submission": s.get(
                    "feedback_after_submission",
                    "Thank you so much for taking the time to complete the survey, your feedback really makes a difference.",
                ),
                "starred": s.get("starred", 0),
                "background_color": s.get("background_color", ""),
                "created": s["created_at"],
                "updated": s["updated_at"],
            },
        )

        survey_pk = conn.execute(
            text("SELECT id FROM surveys WHERE survey_id = :sid"),
            {"sid": s["survey_id"]},
        ).scalar()
        if survey_pk is None:
            continue

        for q in s["questions"]:
            conn.execute(
                text(
                    """
                    INSERT OR IGNORE INTO survey_questions (
                        question_id, survey_id, display_order, name, type, required,
                        show_as_dropdown, add_weight_to_choices, support_bo,
                        question_sub_name, question_tips,
                        min_check, max_check, min_character, max_character,
                        case_sensitive, correct_answer_ids,
                        created_at, updated_at
                    ) VALUES (
                        :qid, :sid, :ord, :name, :type, :required,
                        :show_as_dropdown, 0, 0, '', '',
                        :min_check, :max_check, :min_character, :max_character,
                        :case_sensitive, :correct_answer_ids,
                        :created, :updated
                    )
                    """
                ),
                {
                    "qid": q["question_id"],
                    "sid": survey_pk,
                    "ord": q["order"],
                    "name": q["name"],
                    "type": q["type"],
                    "required": q.get("required", 0),
                    "show_as_dropdown": q.get("show_as_dropdown", 0),
                    "min_check": q.get("min_check", 0),
                    "max_check": q.get("max_check", 0),
                    "min_character": q.get("min_character", 0),
                    "max_character": q.get("max_character", 0),
                    "case_sensitive": q.get("case_sensitive", 0),
                    "correct_answer_ids": json.dumps(q.get("correct", [])),
                    "created": s["created_at"],
                    "updated": s["updated_at"],
                },
            )

            q_pk = conn.execute(
                text("SELECT id FROM survey_questions WHERE question_id = :qid"),
                {"qid": q["question_id"]},
            ).scalar()
            if q_pk is None:
                continue

            for choice_id, value, order in q.get("choices", []):
                conn.execute(
                    text(
                        """
                        INSERT OR IGNORE INTO survey_choices (
                            choice_id, question_id, display_order, value, label, weight
                        ) VALUES (:cid, :qid, :ord, :value, '', 0)
                        """
                    ),
                    {
                        "cid": choice_id,
                        "qid": q_pk,
                        "ord": order,
                        "value": value,
                    },
                )


def downgrade() -> None:
    conn = op.get_bind()
    survey_ids = [s["survey_id"] for s in _SURVEYS]
    placeholders = ",".join(f":s{i}" for i in range(len(survey_ids)))
    params = {f"s{i}": sid for i, sid in enumerate(survey_ids)}
    conn.execute(
        text(f"DELETE FROM surveys WHERE survey_id IN ({placeholders})"), params
    )
