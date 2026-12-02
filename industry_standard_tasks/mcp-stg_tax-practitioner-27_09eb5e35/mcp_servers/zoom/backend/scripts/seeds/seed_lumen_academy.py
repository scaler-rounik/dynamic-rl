"""Lumen Academy — comprehensive seed.

Wipes existing meeting/recording/summary/survey/transcript/etc. data
seeded by prior alembic migrations and re-populates the database with
a realistic Lumen Academy dataset built around Sarah Mitchell's Zoom.

Idempotent on `pnpm reset`. Sarah's row at user_id=1 is preserved and
updated in place; everything else is wiped and re-inserted.
"""

from __future__ import annotations

import json
import random
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import (
    CalendarIntegration,
    Meeting,
    MeetingAlternativeHost,
    MeetingAttachment,
    MeetingInvitee,
    MeetingParticipant,
    MeetingPoll,
    PersonalDevice,
    Recording,
    Summary,
    SummarySection,
    Survey,
    SurveyChoice,
    SurveyMeetingLink,
    SurveyQuestion,
    SurveyResponse,
    Transcript,
    User,
    UserLicense,
    UserLinkedAccount,
    UserSession,
    UserSettings,
)
from app.models.meeting import MeetingMessage
from app.models.recording import RecordingChatMessage

from scripts.seeds.lumen import cast as cast_mod
from scripts.seeds.lumen import (
    chat as chat_mod,
    curriculum,
    polls as polls_mod,
    profile as profile_mod,
    schedule as schedule_mod,
    summaries as summaries_mod,
    surveys as surveys_mod,
    transcripts as transcripts_mod,
)

# Deterministic randomness so seeds are reproducible.
_RNG = random.Random(20260505)


# ---------------------------------------------------------------------------
# Wipe — clear data seeded by migrations / prior runs.
# ---------------------------------------------------------------------------
def _wipe(db: Session) -> None:
    """Delete every row this seeder owns. Sarah at user_id=1 stays.

    Order matters because of FK constraints — children before parents.
    """
    print("  → Wiping prior seed data...")
    # Survey graph
    db.execute(_d("survey_responses"))
    db.execute(_d("survey_meeting_links"))
    db.execute(_d("survey_skip_logic"))
    db.execute(_d("survey_choices"))
    db.execute(_d("survey_questions"))
    db.execute(_d("surveys"))
    # Summaries
    db.execute(_d("summary_shares"))
    db.execute(_d("summary_sections"))
    db.execute(_d("summaries"))
    # Transcripts
    db.execute(_d("transcript_shares"))
    db.execute(_d("transcripts"))
    # Recordings — preserve the 3 main-branch demo recordings (host_id=1)
    # that the new Recording Player feature renders. We don't seed any of our
    # own recordings; the migration-seeded ones survive untouched.
    # Meeting children
    db.execute(_d("meeting_messages"))
    db.execute(_d("meeting_polls"))
    db.execute(_d("meeting_attachments"))
    db.execute(_d("meeting_participants"))
    db.execute(_d("meeting_alternative_hosts"))
    db.execute(_d("meeting_invitees"))
    db.execute(_d("meeting_registrants"))
    db.execute(_d("meeting_qa"))
    db.execute(_d("meeting_interpretation"))
    db.execute(_d("meetings"))
    # Sarah-owned profile data
    db.execute(_d("user_sessions"))
    db.execute(_d("user_licenses"))
    db.execute(_d("user_linked_accounts"))
    db.execute(_d("personal_devices"))
    db.execute(_d("personal_contacts"))
    db.execute(_d("calendar_integrations"))
    # Anyone other than Sarah — students/instructors/TAs are user rows too.
    # Skip users that still own a demo recording: deleting them would
    # cascade-drop the recording (recordings.host_id FK has ON DELETE
    # CASCADE), undoing the migration-seeded fixtures we explicitly want
    # to keep. The lumen flow only needs Sarah's network of contacts, so
    # leaving an extra orphaned host row behind is harmless.
    db.execute(
        _d(
            "users",
            "id <> 1 AND id NOT IN ("
            "SELECT host_id FROM recordings WHERE deleted_at IS NULL"
            ")",
        )
    )
    db.commit()


def _d(table: str, where: str | None = None):
    from sqlalchemy import text
    sql = f"DELETE FROM {table}"
    if where:
        sql += f" WHERE {where}"
    return text(sql)


# ---------------------------------------------------------------------------
# Sarah Mitchell — update existing user_id=1 + seed her profile graph.
# ---------------------------------------------------------------------------
def _seed_sarah(db: Session) -> User:
    print("  → Updating Sarah Mitchell (user_id=1)...")
    sarah = db.query(User).filter(User.id == 1).one()
    for key, value in profile_mod.PROFILE.items():
        setattr(sarah, key, value)

    # Linked accounts
    for provider, external_id in profile_mod.LINKED_ACCOUNTS:
        db.add(UserLinkedAccount(
            user_id=1, provider=provider, external_id=external_id,
        ))

    # Licenses
    for product, status, capacity in profile_mod.LICENSES:
        db.add(UserLicense(
            user_id=1, product=product, status=status, capacity=capacity,
        ))

    # Sessions
    for name, version, os_name, location, ts, is_current in profile_mod.SESSIONS:
        db.add(UserSession(
            user_id=1, device_name=name, device_version=version, os=os_name,
            last_login_location=location,
            last_login_at=datetime.fromisoformat(ts),
            is_current=is_current,
        ))

    # Devices
    for name, dev_type, os_name, version, ts in profile_mod.DEVICES:
        db.add(PersonalDevice(
            user_id=1, name=name, device_type=dev_type, os=os_name, version=version,
            last_seen_at=datetime.fromisoformat(ts),
        ))

    # Calendar integration
    db.add(CalendarIntegration(user_id=1, **profile_mod.CALENDAR_INTEGRATION))

    # User settings — minimal sane defaults so the settings page renders.
    if not db.query(UserSettings).filter(UserSettings.user_id == 1).first():
        db.add(UserSettings(
            user_id=1,
            schedule_meeting_json=json.dumps({"host_video": True, "participant_video": True}),
            recording_json=json.dumps({"local_recording": True, "cloud_recording": True}),
            ai_companion_json=json.dumps({"meeting_summary_with_ai": True}),
        ))

    db.flush()
    return sarah


# ---------------------------------------------------------------------------
# Seed cast — students, TAs, guest instructors, prospects, partners, ops.
# ---------------------------------------------------------------------------
def _seed_people(db: Session) -> dict[str, User]:
    """Insert users for the cast and return a {email: user} lookup."""
    print("  → Seeding cast (TAs, instructors, students, partners)...")
    palette = ["#3a8d6b", "#3b6fb1", "#a23a8d", "#8d6b3a", "#b13b6f",
               "#3b8db1", "#6b3a8d", "#8d3a3a", "#3a8d3a", "#8d8d3a"]
    out: dict[str, User] = {}
    for idx, person in enumerate(cast_mod.all_non_admin_people()):
        u = User(
            email=person.email,
            display_name=person.display_name,
            first_name=person.first_name,
            last_name=person.last_name,
            avatar_initials_color=palette[idx % len(palette)],
            time_zone="America/Los_Angeles",
            language="en",
            date_format="mm/dd/yyyy",
            time_format="12h",
            plan_type="workplace_basic",
            pmi=str(_RNG.randint(10**10, 10**11 - 1)),  # 11-digit PMI
            pmi_passcode=secrets.token_urlsafe(4)[:6],
            pmi_use_for_instant=0,
            is_account_owner=0,
        )
        db.add(u)
        db.flush()
        out[person.email] = u
    return out


# ---------------------------------------------------------------------------
# Meetings + children
# ---------------------------------------------------------------------------
def _invitees_for(plan: schedule_mod.MeetingPlan) -> list[cast_mod.Person]:
    """Choose the invitee/participant list for a plan based on its kind."""
    kind = plan.invitee_kind
    if kind == "cohort":
        if plan.cohort == "fswd_47":
            pool = cast_mod.FSWD_47_STUDENTS
        elif plan.cohort == "fswd_46":
            pool = cast_mod.FSWD_46_STUDENTS
        elif plan.cohort == "dsa_12":
            pool = cast_mod.DSA_12_STUDENTS
        else:
            pool = cast_mod.FSWD_47_STUDENTS
        if plan.invitee_count is not None:
            return _RNG.sample(pool, min(plan.invitee_count, len(pool)))
        return list(pool)
    if kind == "fswd46_alumni":
        return list(cast_mod.FSWD_46_STUDENTS)
    if kind == "prospects":
        return list(cast_mod.PROSPECTIVE_STUDENTS)
    if kind == "partners":
        return list(cast_mod.HIRING_PARTNERS)
    if kind == "staff":
        return list(cast_mod.TAS) + list(cast_mod.LUMEN_OPS)
    if kind == "single_student":
        # Caller will resolve via alt_host_keys / explicit; pick first alumni name.
        return []
    if kind == "single_ta":
        return []
    return []


def _meeting_id() -> str:
    return str(_RNG.randint(10**10, 10**11 - 1))


def _passcode() -> str:
    return secrets.token_urlsafe(4)[:6]


def _zoom_join_url(mid: str) -> str:
    return f"/j/{mid}"


def _pulse_poll_for(topic_title: str) -> polls_mod.Poll:
    """Generic end-of-class pulse poll for any cohort class without 2 bespoke polls."""
    return polls_mod.Poll(
        title="End-of-Class Pulse",
        questions=[
            polls_mod.PollQuestion(
                title=f"How was today's {topic_title} class?",
                answers=["🔥 Loved it", "👍 Solid", "😐 Okay", "👎 Tough"],
                correct_index=-1,
            ),
            polls_mod.PollQuestion(
                title="Pacing felt:",
                answers=["Too slow", "Just right", "Too fast"],
                correct_index=-1,
            ),
        ],
    )


def _polls_payload(polls: list[polls_mod.Poll]) -> str:
    """Convert curriculum poll specs to the questions_json shape used by the model."""
    out = []
    for p in polls:
        questions = []
        for q in p.questions:
            questions.append({
                "name": q.title,
                "type": "single_choice" if q.correct_index >= 0 else "single_choice_opinion",
                "answers": q.answers,
                "correct_answers": [q.correct_index] if q.correct_index >= 0 else [],
            })
        out.append({"title": p.title, "questions": questions})
    return json.dumps(out)


def _seed_one_meeting(
    db: Session,
    plan: schedule_mod.MeetingPlan,
    people: dict[str, User],
) -> Meeting:
    # Resolve title/description from curriculum or one-off bank.
    if plan.topic_key in curriculum.ALL_TOPICS:
        topic = curriculum.ALL_TOPICS[plan.topic_key]
    else:
        topic = curriculum.one_off(plan.topic_key)
    title = plan.title_override or topic.title
    description = plan.description_override or topic.description

    mid = _meeting_id()
    pwd = _passcode()
    recurrence_rule = None
    if plan.is_recurring:
        # FE schema is { type, interval, endType, endAfter, endDate, skippedDates }
        # serialised as JSON. The supported types are Daily / Weekly / Monthly
        # / "No Fixed Time". Series with multiple BYDAY values can't be
        # represented here, so they are kept as individual scheduled rows.
        weekly_after = {
            schedule_mod.RS_OFFICE_HOURS: 12,
            schedule_mod.RS_TA_SYNC: 12,
            schedule_mod.RS_TEAM_STANDUP: 12,
        }.get(plan.recurrence_series)
        if weekly_after is not None:
            recurrence_rule = json.dumps({
                "type": "Weekly",
                "interval": 1,
                "endType": "afterCount",
                "endDate": None,
                "endAfter": weekly_after,
                "skippedDates": [],
            })

    is_past = plan.start < schedule_mod.TODAY
    status = "ended" if is_past else "waiting"

    meeting = Meeting(
        meeting_id=mid,
        host_id=1,
        topic=title,
        description=description,
        type="recurring" if plan.is_recurring else "scheduled",
        status=status,
        start_time=plan.start,
        duration_minutes=plan.duration_minutes,
        time_zone="(GMT-08:00) Pacific Time (US and Canada)",
        is_recurring=1 if plan.is_recurring else 0,
        recurrence_rule=recurrence_rule,
        join_url=_zoom_join_url(mid),
        invite_link=f"{_zoom_join_url(mid)}?pwd={pwd}",
        passcode=pwd,
        is_pmi=0,
        waiting_room=1,
        require_authentication=0,
        auto_recording=plan.auto_recording,
        join_before_host=0,
        mute_upon_entry=1 if plan.invitee_kind == "cohort" else 0,
        approval_type=2,
        host_video_on=1,
        participant_video_on=1,
        audio_options="both",
        encryption="enhanced",
        meeting_chat_continuous=1,
        my_notes_share=1,
        ai_auto_start=1,
        ai_auto_start_summary=1,
        ai_auto_start_questions=0,
        ai_summary_template="general_template",
        deleted_at=schedule_mod.TODAY if plan.is_in_trash else None,
    )
    db.add(meeting)
    db.flush()

    # Alternative hosts
    for alt_email in plan.alt_host_keys:
        u = people.get(alt_email)
        if u is not None:
            db.add(MeetingAlternativeHost(meeting_id=meeting.id, user_id=u.id))

    # Invitees
    invitees = _invitees_for(plan)
    invitee_at = plan.start - timedelta(days=2)
    for person in invitees:
        u = people.get(person.email)
        db.add(MeetingInvitee(
            meeting_id=meeting.id,
            email=person.email,
            name=person.display_name,
            user_id=u.id if u else None,
            response="accepted" if is_past else _RNG.choice(["pending", "accepted", "accepted"]),
            invited_at=invitee_at,
        ))

    if plan.is_in_trash:
        return meeting

    if is_past:
        _seed_past_artifacts(db, plan, meeting, topic, title, description, invitees, people)
    else:
        _seed_upcoming_attachment(db, plan, meeting, topic)

    return meeting


def _seed_past_artifacts(
    db: Session,
    plan: schedule_mod.MeetingPlan,
    meeting: Meeting,
    topic: curriculum.Topic,
    title: str,
    description: str,
    invitees: list[cast_mod.Person],
    people: dict[str, User],
) -> None:
    # Participants — most invitees actually showed up.
    end = plan.start + timedelta(minutes=plan.duration_minutes)
    attended = [p for p in invitees if _RNG.random() > 0.15] or invitees
    for i, person in enumerate(attended):
        u = people.get(person.email)
        join = plan.start + timedelta(minutes=_RNG.randint(0, 4))
        leave = end - timedelta(minutes=_RNG.randint(0, 5))
        db.add(MeetingParticipant(
            meeting_id=meeting.id,
            user_id=u.id if u else None,
            display_name=person.display_name,
            email=person.email,
            join_time=join,
            leave_time=leave,
            duration_seconds=int((leave - join).total_seconds()),
            role="host" if i == 0 and not plan.alt_host_keys else "attendee",
            status="left",
            mic_on=0,
            video_on=1 if _RNG.random() < 0.4 else 0,
        ))

    # Polls
    if plan.polls_enabled:
        polls = list(polls_mod.polls_for(plan.topic_key))
        if len(polls) < 2:
            polls.append(_pulse_poll_for(title))
        for poll in polls:
            db.add(MeetingPoll(
                meeting_id=meeting.id,
                title=poll.title,
                questions_json=_polls_payload([poll]),
                anonymous=0,
                status="ended",
                created_at=plan.start + timedelta(minutes=_RNG.randint(15, 60)),
            ))

    # Attachment (slides)
    db.add(MeetingAttachment(
        meeting_id=meeting.id,
        file_name=f"{plan.topic_key}-slides.pdf",
        file_size=_RNG.randint(800_000, 4_000_000),
        file_type="application/pdf",
        file_url=f"/storage/slides/{plan.topic_key}.pdf",
        uploaded_by=1,
        uploaded_at=plan.start - timedelta(hours=2),
    ))

    # Chat messages — realistic, topic-aware, with varied senders.
    ta_names = []
    for alt_email in plan.alt_host_keys:
        u = people.get(alt_email)
        if u is not None:
            ta_names.append(u.display_name)
    if not ta_names:
        ta_names = ["Tyler Morgan", "Hannah Foster"]
    chat = chat_mod.build_chat(
        topic_key=plan.topic_key,
        topic_title=title,
        duration_minutes=plan.duration_minutes,
        attendees=attended,
        ta_names=ta_names,
        rng=_RNG,
    )
    for line in chat:
        db.add(MeetingMessage(
            meeting_id=meeting.id,
            sender_participant_id=None,
            sender_name=line.sender_name,
            recipient=line.recipient,
            body=line.body,
            sent_at=plan.start + timedelta(seconds=line.offset_seconds),
        ))

    # No recording is created — Lumen Academy uses transcripts + summaries only.
    if not plan.has_recording:
        return

    # Standalone Transcript row (one per past class)
    transcript_lines = transcripts_mod.transcript_for(plan.topic_key, title)
    transcript_uuid = secrets.token_hex(16)
    db.add(Transcript(
        uuid=transcript_uuid,
        meeting_id=meeting.id,
        host_id=1,
        topic=title,
        start_time=plan.start,
        duration_seconds=plan.duration_minutes * 60,
        file_size_bytes=sum(len(line) for _, _, line in transcript_lines),
        download_url=f"/transcript/{transcript_uuid}/download.vtt",
        language="en",
        generated_at=plan.start + timedelta(hours=1),
        in_trash=0,
    ))

    # Summary + sections
    sections = summaries_mod.summary_for(plan.topic_key, title)
    summary = Summary(
        meeting_id=meeting.id,
        host_id=1,
        topic=title,
        meeting_uuid=secrets.token_hex(16),
        template="general_template",
        summary_text=sections[0].body if sections else description,
        next_steps=next((s.body for s in sections if s.section_type == "next_steps"), None),
        summary_language="en",
        duration_seconds=plan.duration_minutes * 60,
        started_at=plan.start,
        in_trash=0,
    )
    db.add(summary)
    db.flush()
    for idx, sec in enumerate(sections):
        db.add(SummarySection(
            summary_id=summary.id,
            section_type=sec.section_type,
            title=sec.title,
            body=sec.body,
            order_index=idx,
        ))


def _seed_upcoming_attachment(
    db: Session,
    plan: schedule_mod.MeetingPlan,
    meeting: Meeting,
    topic: curriculum.Topic,
) -> None:
    """Upcoming meetings get a slides PDF + pre-staged draft polls.

    Real instructors prep polls before launching a class — Zoom keeps them
    in `draft` status until the host triggers them in-meeting.
    """
    db.add(MeetingAttachment(
        meeting_id=meeting.id,
        file_name=f"{topic.key}-prep.pdf",
        file_size=_RNG.randint(300_000, 1_500_000),
        file_type="application/pdf",
        file_url=f"/storage/prep/{topic.key}.pdf",
        uploaded_by=1,
    ))
    # Pre-stage polls for upcoming cohort classes (skip for non-class meetings).
    if not plan.polls_enabled:
        return
    polls = list(polls_mod.polls_for(plan.topic_key))
    if len(polls) < 2:
        polls.append(_pulse_poll_for(topic.title))
    for poll in polls:
        db.add(MeetingPoll(
            meeting_id=meeting.id,
            title=poll.title,
            questions_json=_polls_payload([poll]),
            anonymous=0,
            status="draft",
            created_at=plan.start - timedelta(days=2),
        ))


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
def _fswd_classes(*indices: int) -> list[str]:
    return [f"fswd47_class_{i:02d}" for i in indices]


def _dsa_classes(*indices: int) -> list[str]:
    return [f"dsa12_class_{i:02d}" for i in indices]


_SURVEY_LINK_BY_KEY: dict[str, list[str]] = {
    # ---- Surveys (type=4) — feedback forms, attached to the closing class
    # of the week being surveyed.
    "fswd47_wk1_feedback": _fswd_classes(3),
    "fswd47_wk2_feedback": _fswd_classes(6),
    "fswd47_wk3_feedback": _fswd_classes(9),
    "fswd47_wk4_feedback": _fswd_classes(12),
    "fswd47_wk5_feedback": _fswd_classes(15),
    "fswd47_mid_pulse": _fswd_classes(12, 13, 14, 15),
    "dsa12_wk1_feedback": _dsa_classes(2),
    "dsa12_wk2_feedback": _dsa_classes(4),
    "dsa12_wk3_feedback": _dsa_classes(6),
    "dsa12_wk4_feedback": _dsa_classes(8),
    "fswd46_capstone_feedback": ["fswd_46_capstone_grad"],
    "fswd46_alumni_panel_feedback": ["fswd46_alumni_panel"],
    "guest_sysdesign_feedback": ["guest_sysdesign_brooks"],
    "guest_db_feedback": ["guest_db_carter"],
    "info_session_followup": ["info_session_apr18", "info_session_apr25"],
    "instructor_pulse": _fswd_classes(9, 12, 15),

    # ---- Library Polls (type=2) — broad coverage across cohort classes.
    "poll_pacing_pulse": _fswd_classes(3, 6, 9, 12, 15) + _dsa_classes(2, 4),
    "poll_topic_preference": _fswd_classes(4, 5, 6, 11),
    "poll_energy_check": _dsa_classes(3, 5, 7, 9, 11),
    "poll_recap_request": _fswd_classes(7, 10, 13, 16, 19),
    "poll_capstone_track": _fswd_classes(13, 17, 20),
    "poll_office_hours_time": ["office_hours_02", "office_hours_05"],
    "poll_difficulty_check": _fswd_classes(8, 11, 14, 17) + _dsa_classes(6, 10),
    "poll_pair_up_vote": _fswd_classes(15, 18, 21),
    "poll_project_idea": _fswd_classes(22, 25, 26),
    "poll_break_vote": _fswd_classes(2, 5, 8) + _dsa_classes(2, 4, 6),

    # ---- Library Quizzes (type=3) — one per major topic, attached to all
    # classes in that topic week so the quiz appears on every relevant
    # class detail page.
    "quiz_html_css": _fswd_classes(1, 2, 3),
    "quiz_css_mastery": _fswd_classes(4, 5, 6),
    "quiz_js_fundamentals": _fswd_classes(7, 8, 9),
    "quiz_functions_closures": _fswd_classes(8),
    "quiz_dom_events": _fswd_classes(10),
    "quiz_async_js": _fswd_classes(10, 11, 12),
    "quiz_components_props": _fswd_classes(13, 14, 15),
    "quiz_react_hooks": _fswd_classes(16, 17, 18),
    "quiz_routing_data": _fswd_classes(19, 20, 21),
    "quiz_node_express": _fswd_classes(22, 23, 24),
    "quiz_sql_basics": _fswd_classes(25, 26, 27),
    "quiz_auth_security": [],   # week 10 — not yet scheduled in this 9-week window
    "quiz_devops": [],           # week 11 — out of seeded window
    "quiz_system_design": [],    # week 12 — out of seeded window
    "quiz_dsa_bigO": _dsa_classes(1, 2),
    "quiz_dsa_strings": _dsa_classes(3, 4),
    "quiz_dsa_linked_stacks": _dsa_classes(5, 6),
    "quiz_dsa_trees_heaps": _dsa_classes(7, 8),
    "quiz_dsa_graphs": _dsa_classes(9, 10),
    "quiz_dsa_dp": _dsa_classes(13, 14),
}


def _seed_surveys(db: Session, slug_to_meeting: dict[str, Meeting]) -> None:
    print("  → Seeding surveys...")
    for s in surveys_mod.SURVEYS:
        survey = Survey(
            survey_id=secrets.token_hex(16),
            host_id=1,
            name=s.name,
            internal_name=s.name,
            description=s.description,
            type=s.type,
            status=1 if s.in_trash else 0,
            anonymous=0,
            numbered_questions=1,
            show_question_type=0,
            feedback_after_submission="Thanks for the feedback!",
            published=0 if s.in_trash else 1,
            starred=1 if s.starred else 0,
            background_color="",
            header_image_url="",
            main_language="en-US",
            deleted_at=schedule_mod.TODAY if s.in_trash else None,
        )
        db.add(survey)
        db.flush()

        # Questions + choices
        for q_idx, q in enumerate(s.questions, start=1):
            sq = SurveyQuestion(
                question_id=secrets.token_hex(12),
                survey_id=survey.id,
                display_order=q_idx,
                name=q.name,
                type=q.type,
                required=1 if q.required else 0,
            )
            db.add(sq)
            db.flush()
            choice_rows: list[SurveyChoice] = []
            for c_idx, choice in enumerate(q.choices, start=1):
                row = SurveyChoice(
                    choice_id=secrets.token_hex(12),
                    question_id=sq.id,
                    display_order=c_idx,
                    value=choice.label,
                    label=choice.label,
                    weight=choice.weight,
                )
                db.add(row)
                choice_rows.append(row)
            db.flush()
            # Quiz-style correct answer wiring
            if getattr(q, "correct_index", -1) >= 0 and choice_rows:
                idx = q.correct_index
                if 0 <= idx < len(choice_rows):
                    sq.correct_answer_ids = json.dumps([choice_rows[idx].choice_id])

        # Attach to meetings
        for slug in _SURVEY_LINK_BY_KEY.get(s.key, []):
            m = slug_to_meeting.get(slug)
            if m is None:
                continue
            db.add(SurveyMeetingLink(
                survey_id=survey.id,
                meeting_id=m.meeting_id,
                launched_at=m.start_time,
            ))

        # Synthetic response volume so the library list doesn't show "0".
        # Polls draw the largest crowd, quizzes a bit less, surveys least.
        if not s.in_trash:
            if s.type == 2:
                count = _RNG.randint(30, 95)
            elif s.type == 3:
                count = _RNG.randint(18, 60)
            else:
                count = _RNG.randint(10, 45)
            base = schedule_mod.TODAY
            for i in range(count):
                db.add(SurveyResponse(
                    survey_id=survey.id,
                    respondent_id=f"resp-{survey.id}-{i:03d}",
                    submitted_at=base - timedelta(minutes=(i * 7919) % (24 * 60)),
                ))

    db.flush()


# ---------------------------------------------------------------------------
# Trashed extras — soft-delete a few transcripts and summaries so the trash
# pages light up. (Recordings are no longer seeded.)
# ---------------------------------------------------------------------------
def _trash_some_artifacts(db: Session) -> None:
    print("  → Trashing a few past artifacts (transcripts/summaries)...")
    # Trash 5 standalone transcripts
    tx_targets = (
        db.query(Transcript)
        .filter(Transcript.in_trash == 0)
        .order_by(Transcript.id.desc())
        .limit(5).all()
    )
    for t in tx_targets:
        t.in_trash = 1
        t.trashed_at = schedule_mod.TODAY - timedelta(days=_RNG.randint(1, 10))

    # Trash 5 summaries
    sum_targets = (
        db.query(Summary)
        .filter(Summary.in_trash == 0)
        .order_by(Summary.id.desc())
        .limit(5).all()
    )
    for s in sum_targets:
        s.in_trash = 1
        s.trashed_at = schedule_mod.TODAY - timedelta(days=_RNG.randint(1, 10))


_DEMO_RECORDING_LINKS = {
    # rec-001 / rec-002 / rec-003 are the migration-seeded demo recordings
    # whose video content was generated for these specific lectures.
    # Linking them here makes the recording detail / playback page show
    # the same Meeting ID the user sees on the Previous Meetings list,
    # and feeds `_seed_recording_chat` so the Chat Messages tab gets
    # transcript-aligned exchanges.
    "rec-001": "fswd_w5_c1",     # Intro to React & JSX
    "rec-002": "fswd_w4_c3",     # Async/Await & Fetch API
    "rec-003": "great_engineer", # How to be a great software engineer
}


def _initials_for(name: str) -> str:
    """Mirror the API parser: first letters of non-digit tokens, capped at 2.
    `Ajay yadav 123` → `AY`, `Sarah Mitchell` → `SM`."""
    parts = [p for p in name.split() if p and not p.isdigit()]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()


def _format_mmss(total_seconds: int) -> str:
    m, s = divmod(max(0, total_seconds), 60)
    return f"{m:02d}:{s:02d}"


def _link_demo_recordings(
    db: Session, topic_to_meeting: dict[str, Meeting]
) -> None:
    """Wire the migration-seeded demo recordings to the freshly-inserted
    Lumen meetings they thematically belong to. Lumen wipes and re-seeds
    meetings on every run, so the FK has to be re-applied here rather
    than baked into the recording's own seed migration. Also reseeds the
    recording chat panel from the lumen exchange scripts so the messages
    align with the lecture transcript."""
    linked = 0
    for uuid, topic_key in _DEMO_RECORDING_LINKS.items():
        meeting = topic_to_meeting.get(topic_key)
        if meeting is None:
            continue
        recording = (
            db.query(Recording).filter(Recording.uuid == uuid).one_or_none()
        )
        if recording is None:
            continue
        recording.meeting_id = meeting.id
        linked += 1
        _seed_recording_chat(db, recording, meeting, topic_key)
    print(f"  → linked {linked} demo recording(s) to lumen meetings")


def _seed_recording_chat(
    db: Session,
    recording: Recording,
    meeting: Meeting,
    topic_key: str,
) -> None:
    """Build the recording's playback chat panel from the lumen topic
    exchange script. Picks a couple of real participants for the student
    turns so avatar colors come from `users.avatar_initials_color` and
    the names match who was actually in the meeting."""

    # Wipe any prior rows for this recording so re-running `pnpm reset`
    # never duplicates the seeded chat (the migration seeded 2 rows for
    # rec-001 historically — those get cleared too).
    db.query(RecordingChatMessage).filter(
        RecordingChatMessage.recording_id == recording.id
    ).delete()

    exchanges = chat_mod._exchange_for(topic_key)
    if not exchanges:
        return

    # Resolve speakers for each role. Fall back to display-name strings
    # when no User row exists (keeps the panel rendering even on an
    # incomplete seed).
    sarah = db.query(User).filter(User.id == 1).one_or_none()

    ta_name: str | None = None
    ta_user: User | None = None
    alt_host = (
        db.query(MeetingAlternativeHost)
        .filter(MeetingAlternativeHost.meeting_id == meeting.id)
        .first()
    )
    if alt_host is not None:
        ta_user = (
            db.query(User).filter(User.id == alt_host.user_id).one_or_none()
        )
        if ta_user is not None:
            ta_name = ta_user.display_name

    # Pick two distinct students from the meeting's participant list.
    student_users: list[User] = []
    parts = (
        db.query(MeetingParticipant)
        .filter(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id.isnot(None),
        )
        .order_by(MeetingParticipant.id.asc())
        .limit(8)
        .all()
    )
    for p in parts:
        u = db.query(User).filter(User.id == p.user_id).one_or_none()
        if u is None or u.id == 1:
            continue
        if ta_user is not None and u.id == ta_user.id:
            continue
        student_users.append(u)
        if len(student_users) >= 2:
            break

    # Spread messages across the recording's actual duration. We aim to
    # land the last cue around 80% of the way in so the panel still has
    # room to scroll on shorter videos.
    duration = recording.duration_seconds or 30
    span_end = max(20, int(duration * 0.85))
    if len(exchanges) > 1:
        step = max(1, span_end // (len(exchanges) - 1))
    else:
        step = 0

    student_idx = 0
    for i, (role, body) in enumerate(exchanges):
        offset = min(span_end, i * step + 4)

        if role == "sarah":
            sender_name = sarah.display_name if sarah else "Sarah Mitchell"
            sender_color = (
                sarah.avatar_initials_color if sarah else "#3a8d6b"
            ) or "#3a8d6b"
            sender_user_id = sarah.id if sarah else None
        elif role == "ta":
            sender_name = ta_name or "Tyler Morgan"
            sender_color = (
                ta_user.avatar_initials_color if ta_user else "#5e4fa2"
            ) or "#5e4fa2"
            sender_user_id = ta_user.id if ta_user else None
        else:  # student
            if student_users:
                u = student_users[student_idx % len(student_users)]
                student_idx += 1
                sender_name = u.display_name
                sender_color = u.avatar_initials_color or "#1a73e8"
                sender_user_id = u.id
            else:
                sender_name = "Student"
                sender_color = "#1a73e8"
                sender_user_id = None

        db.add(
            RecordingChatMessage(
                recording_id=recording.id,
                sender_user_id=sender_user_id,
                sender_name=sender_name,
                sender_initials=_initials_for(sender_name),
                sender_color=sender_color,
                timestamp_label=_format_mmss(offset),
                sent_at_seconds=offset,
                body=body,
            )
        )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def seed(db: Session) -> None:
    """Wipe and seed Lumen Academy data. Called from scripts/seed.py."""
    print("\n📚 Seeding Lumen Academy dataset")
    print("-" * 70)
    _wipe(db)

    _seed_sarah(db)
    db.flush()

    people = _seed_people(db)
    db.flush()

    # Build full plan list and insert each meeting + children.
    plans = schedule_mod.build_plan()
    print(f"  → Seeding {len(plans)} meetings...")
    slug_to_meeting: dict[str, Meeting] = {}
    topic_to_meeting: dict[str, Meeting] = {}
    for plan in plans:
        m = _seed_one_meeting(db, plan, people)
        slug_to_meeting[plan.slug] = m
        # Topic_key is the curriculum id ("fswd_w5_c1") that we use to
        # match recordings to lectures regardless of which cohort the
        # plan belongs to. Most one-off plans share `topic_key="one_off"`,
        # so we only keep the first match per curriculum key.
        if plan.topic_key not in topic_to_meeting:
            topic_to_meeting[plan.topic_key] = m
    db.flush()

    _seed_surveys(db, slug_to_meeting)
    _trash_some_artifacts(db)
    _link_demo_recordings(db, topic_to_meeting)

    db.commit()

    # Quick summary print
    n_meetings = db.query(Meeting).count()
    n_past = db.query(Meeting).filter(Meeting.start_time < schedule_mod.TODAY).count()
    n_trashed = db.query(Meeting).filter(Meeting.deleted_at.isnot(None)).count()
    n_summaries = db.query(Summary).count()
    n_surveys = db.query(Survey).count()
    n_polls = db.query(MeetingPoll).count()
    n_transcripts = db.query(Transcript).count()
    n_users = db.query(User).count()

    print("\n  ✓ Lumen Academy data seeded:")
    print(f"     Users:         {n_users}")
    print(f"     Meetings:      {n_meetings} (past: {n_past}, trashed: {n_trashed})")
    print(f"     Transcripts:   {n_transcripts}")
    print(f"     Summaries:     {n_summaries}")
    print(f"     Polls:         {n_polls}")
    print(f"     Surveys:       {n_surveys}")
