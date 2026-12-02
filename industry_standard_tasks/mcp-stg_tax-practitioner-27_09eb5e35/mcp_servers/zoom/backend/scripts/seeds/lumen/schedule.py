"""Meeting schedule generator for Lumen Academy.

Builds the full list of MeetingPlan records that the seeder turns into
Meeting + child rows. Today (2026-05-05) is the reference clock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

# Anchor date — the seed is deterministic against this clock.
TODAY = datetime(2026, 5, 5, 9, 0, 0)  # Tuesday morning Pacific.

# Recurrence series IDs (used to mark which meetings share a series so the UI
# can collapse / expand recurring runs).
RS_FSWD47_LIVE = "rs-fswd47-live"
RS_DSA12_LIVE = "rs-dsa12-live"
RS_OFFICE_HOURS = "rs-office-hours"
RS_TA_SYNC = "rs-ta-sync"
RS_TEAM_STANDUP = "rs-team-standup"


@dataclass
class MeetingPlan:
    slug: str                      # Stable id used inside the seeder
    topic_key: str                 # Curriculum topic key (curriculum.ALL_TOPICS or one_off)
    title_override: str | None     # If set, overrides curriculum.topic.title
    cohort: str | None             # "fswd_47" / "fswd_46" / "dsa_12" / None
    start: datetime                # Local Pacific time
    duration_minutes: int
    is_recurring: bool = False
    recurrence_series: str | None = None
    is_in_trash: bool = False
    auto_recording: str = "cloud"  # cloud / local / none
    alt_host_keys: list[str] = field(default_factory=list)   # cast.Person email lookup
    invitee_kind: str = "cohort"   # cohort / prospects / partners / staff / single_ta / single_student / fswd46_alumni
    invitee_count: int | None = None  # None means "all from kind"
    description_override: str | None = None
    has_recording: bool = True     # past meetings get a recording unless False
    polls_enabled: bool = True

    @property
    def is_past(self) -> bool:
        return self.start < TODAY


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _at(year: int, month: int, day: int, hh: int, mm: int = 0) -> datetime:
    return datetime(year, month, day, hh, mm, 0)


# Topic keys per FSWD-47 week+class slot, sequenced.
_FSWD47_SEQ = [
    "fswd_w1_c1", "fswd_w1_c2", "fswd_w1_c3",
    "fswd_w2_c1", "fswd_w2_c2", "fswd_w2_c3",
    "fswd_w3_c1", "fswd_w3_c2", "fswd_w3_c3",
    "fswd_w4_c1", "fswd_w4_c2", "fswd_w4_c3",
    "fswd_w5_c1", "fswd_w5_c2", "fswd_w5_c3",
    "fswd_w6_c1", "fswd_w6_c2", "fswd_w6_c3",
    "fswd_w7_c1", "fswd_w7_c2", "fswd_w7_c3",
    "fswd_w8_c1", "fswd_w8_c2", "fswd_w8_c3",
    "fswd_w9_c1", "fswd_w9_c2", "fswd_w9_c3",
]

_DSA12_SEQ = [
    "dsa_w1_c1", "dsa_w1_c2",
    "dsa_w2_c1", "dsa_w2_c2",
    "dsa_w3_c1", "dsa_w3_c2",
    "dsa_w4_c1", "dsa_w4_c2",
    "dsa_w5_c1", "dsa_w5_c2",
    "dsa_w6_c1", "dsa_w6_c2",
    "dsa_w7_c1", "dsa_w7_c2",
    "dsa_w8_c1", "dsa_w8_c2",
]


def _fswd47_dates() -> list[datetime]:
    """Mon/Wed/Fri for the first 9 weeks of FSWD-47, starting 2026-04-06.

    Skips Memorial Day Monday (2026-05-25)."""
    start = _at(2026, 4, 6, 18, 0)  # Mon Apr 6, 6 PM PT
    dates: list[datetime] = []
    for week in range(9):  # 9 weeks of class slots = 27 classes (matches _FSWD47_SEQ length)
        monday = start + timedelta(weeks=week)
        for offset_days in (0, 2, 4):  # Mon, Wed, Fri
            d = monday + timedelta(days=offset_days)
            if d.date() == datetime(2026, 5, 25).date():
                continue  # skip Memorial Day
            dates.append(d)
    return dates[:len(_FSWD47_SEQ)]


def _dsa12_dates() -> list[datetime]:
    """Tue/Thu for the first 8 weeks of DSA-12, starting 2026-04-07."""
    start = _at(2026, 4, 7, 19, 0)  # Tue Apr 7, 7 PM PT
    dates: list[datetime] = []
    for week in range(8):
        tuesday = start + timedelta(weeks=week)
        for offset_days in (0, 2):  # Tue, Thu
            dates.append(tuesday + timedelta(days=offset_days))
    return dates[:len(_DSA12_SEQ)]


# ---------------------------------------------------------------------------
# Build plan list
# ---------------------------------------------------------------------------
def build_plan() -> list[MeetingPlan]:
    plans: list[MeetingPlan] = []

    # FSWD-47 live classes — each class is its own scheduled row.
    # M/W/F can't be expressed in the FE recurrence schema (Daily/Weekly/Monthly
    # only), so the cleanest representation is one row per class with each one
    # carrying its own polls/transcript/summary content.
    for idx, (topic_key, dt) in enumerate(zip(_FSWD47_SEQ, _fswd47_dates())):
        ta_pool = ["tyler.morgan@lumenacademy.com", "hannah.foster@lumenacademy.com"]
        plans.append(MeetingPlan(
            slug=f"fswd47_class_{idx+1:02d}",
            topic_key=topic_key,
            title_override=None,
            cohort="fswd_47",
            start=dt,
            duration_minutes=90,
            is_recurring=False,
            alt_host_keys=[ta_pool[idx % 2]],
        ))

    # DSA-12 live classes — same reasoning (T/Th can't be a single weekly rule).
    for idx, (topic_key, dt) in enumerate(zip(_DSA12_SEQ, _dsa12_dates())):
        ta_pool = ["brandon.walsh@lumenacademy.com", "megan.russell@lumenacademy.com"]
        plans.append(MeetingPlan(
            slug=f"dsa12_class_{idx+1:02d}",
            topic_key=topic_key,
            title_override=None,
            cohort="dsa_12",
            start=dt,
            duration_minutes=90,
            is_recurring=False,
            alt_host_keys=[ta_pool[idx % 2]],
        ))

    # FSWD-46 capstone presentations (week 12, Apr 6/8/10) — past-only
    fswd46_capstones = [
        (_at(2026, 4, 6, 17, 0), "fswd_46_capstone_day1", "FSWD-46 Capstone Presentations — Day 1",
         "Capstone presentations from the first half of FSWD-46. Demos + 5-min Q&A per project."),
        (_at(2026, 4, 8, 17, 0), "fswd_46_capstone_day2", "FSWD-46 Capstone Presentations — Day 2",
         "Capstone presentations from the second half of FSWD-46."),
        (_at(2026, 4, 10, 17, 0), "fswd_46_capstone_grad", "FSWD-46 Graduation & Capstone Awards",
         "Final demos, awards, and the official FSWD-46 graduation ceremony."),
    ]
    for dt, slug, title, desc in fswd46_capstones:
        plans.append(MeetingPlan(
            slug=slug,
            topic_key="capstone_demo",
            title_override=title,
            cohort="fswd_46",
            start=dt,
            duration_minutes=120,
            alt_host_keys=["david.brooks@lumenacademy.com", "emily.carter@lumenacademy.com"],
            description_override=desc,
        ))

    # FSWD-46 alumni events
    plans.append(MeetingPlan(
        slug="fswd46_alumni_panel",
        topic_key="alumni_panel",
        title_override="FSWD-46 Alumni Panel — First 30 Days On The Job",
        cohort="fswd_46",
        start=_at(2026, 4, 17, 18, 0),
        duration_minutes=75,
        alt_host_keys=["tyler.morgan@lumenacademy.com"],
    ))
    plans.append(MeetingPlan(
        slug="hiring_aurora",
        topic_key="hiring_intro",
        title_override="Hiring Partner Intro — Aurora Soft",
        cohort="fswd_46",
        start=_at(2026, 4, 22, 14, 0),
        duration_minutes=60,
        invitee_kind="partners",
        alt_host_keys=["marcus.whitfield@aurorasoft.io"],
    ))
    plans.append(MeetingPlan(
        slug="hiring_quantumlytics",
        topic_key="hiring_intro",
        title_override="Hiring Partner Intro — Quantumlytics",
        cohort="fswd_46",
        start=_at(2026, 4, 29, 14, 0),
        duration_minutes=60,
        invitee_kind="partners",
        alt_host_keys=["rebecca.lambert@quantumlytics.com"],
    ))

    # Recurring office hours — Friday 1 PM PT, weekly. Single parent row;
    # the FE expands occurrences forward via expandRecurrence().
    plans.append(MeetingPlan(
        slug="office_hours_01",
        topic_key="office_hours",
        title_override=None,
        cohort="fswd_47",
        start=_at(2026, 4, 10, 13, 0),
        duration_minutes=60,
        is_recurring=True,
        recurrence_series=RS_OFFICE_HOURS,
        alt_host_keys=["tyler.morgan@lumenacademy.com", "hannah.foster@lumenacademy.com"],
        invitee_kind="cohort",
        invitee_count=15,
        polls_enabled=False,
    ))

    # TA sync — Friday 4 PM PT, weekly recurring (internal).
    plans.append(MeetingPlan(
        slug="ta_sync_01",
        topic_key="ta_sync",
        title_override=None,
        cohort=None,
        start=_at(2026, 4, 10, 16, 0),
        duration_minutes=45,
        is_recurring=True,
        recurrence_series=RS_TA_SYNC,
        invitee_kind="staff",
        polls_enabled=False,
    ))

    # Team standup — Monday 9 AM PT, weekly recurring.
    plans.append(MeetingPlan(
        slug="team_standup_01",
        topic_key="team_standup",
        title_override=None,
        cohort=None,
        start=_at(2026, 4, 6, 9, 0),
        duration_minutes=30,
        is_recurring=True,
        recurrence_series=RS_TEAM_STANDUP,
        invitee_kind="staff",
        polls_enabled=False,
    ))

    # Guest lectures
    plans.append(MeetingPlan(
        slug="guest_sysdesign_brooks",
        topic_key="guest_sysdesign",
        title_override=None,
        cohort="fswd_47",
        start=_at(2026, 4, 24, 19, 0),
        duration_minutes=75,
        alt_host_keys=["david.brooks@lumenacademy.com"],
    ))
    plans.append(MeetingPlan(
        slug="guest_db_carter",
        topic_key="guest_db",
        title_override=None,
        cohort="fswd_47",
        start=_at(2026, 5, 1, 19, 30),
        duration_minutes=75,
        alt_host_keys=["emily.carter@lumenacademy.com"],
    ))
    plans.append(MeetingPlan(
        slug="guest_devops_mitchell",
        topic_key="guest_devops",
        title_override=None,
        cohort="fswd_47",
        start=_at(2026, 5, 22, 19, 0),
        duration_minutes=75,
        alt_host_keys=["andrew.mitchell@lumenacademy.com"],
    ))

    # Career talk — recorded as rec-003. Hosted by Sarah, open to FSWD-47.
    # Past date so it shows under "Previous" with a recording attached.
    plans.append(MeetingPlan(
        slug="career_great_engineer",
        topic_key="great_engineer",
        title_override=None,
        cohort="fswd_47",
        start=_at(2026, 5, 4, 11, 0),
        duration_minutes=75,
    ))

    # Prospective student info sessions
    plans.append(MeetingPlan(
        slug="info_session_apr18",
        topic_key="info_session",
        title_override="Prospective Student Info Session — FSWD-48 Cohort",
        cohort=None,
        start=_at(2026, 4, 18, 10, 0),
        duration_minutes=60,
        invitee_kind="prospects",
        alt_host_keys=["rachel.nguyen@lumenacademy.com"],
        polls_enabled=False,
    ))
    plans.append(MeetingPlan(
        slug="info_session_apr25",
        topic_key="info_session",
        title_override="Prospective Student Info Session — FSWD-48 Cohort",
        cohort=None,
        start=_at(2026, 4, 25, 10, 0),
        duration_minutes=60,
        invitee_kind="prospects",
        alt_host_keys=["rachel.nguyen@lumenacademy.com"],
        polls_enabled=False,
    ))
    plans.append(MeetingPlan(
        slug="info_session_may9",
        topic_key="info_session",
        title_override="Prospective Student Info Session — FSWD-48 Cohort",
        cohort=None,
        start=_at(2026, 5, 9, 10, 0),
        duration_minutes=60,
        invitee_kind="prospects",
        alt_host_keys=["rachel.nguyen@lumenacademy.com"],
        polls_enabled=False,
    ))

    # 1:1s and mock interviews
    one_on_one_specs = [
        # (slug, topic_key, title, when, kind, invitee_email, alt_host)
        ("1_1_liam", "1_1_student", "1:1 — Liam Anderson",
         _at(2026, 4, 11, 11, 0), "single_student", "liam.anderson@gmail.com", None),
        ("1_1_sophia", "1_1_student", "1:1 — Sophia Brown",
         _at(2026, 4, 30, 14, 0), "single_student", "sophia.brown@protonmail.com", None),
        ("1_1_ava", "1_1_student", "1:1 — Ava Johnson",
         _at(2026, 5, 12, 14, 0), "single_student", "ava.johnson@gmail.com", None),
        ("1_1_logan", "1_1_student", "1:1 — Logan Clark",
         _at(2026, 5, 19, 14, 0), "single_student", "logan.clark@icloud.com", None),
        ("1_1_grace", "1_1_student", "1:1 — Grace Nelson",
         _at(2026, 5, 26, 14, 0), "single_student", "grace.nelson@gmail.com", None),
        ("1_1_madison", "1_1_student", "1:1 — Madison Adams",
         _at(2026, 6, 2, 14, 0), "single_student", "madison.adams@yahoo.com", None),
        ("1_1_tyler", "1_1_ta", "1:1 — Tyler Morgan (TA)",
         _at(2026, 4, 18, 15, 30), "single_ta", "tyler.morgan@lumenacademy.com", None),
        ("1_1_hannah", "1_1_ta", "1:1 — Hannah Foster (TA)",
         _at(2026, 4, 25, 15, 30), "single_ta", "hannah.foster@lumenacademy.com", None),
        ("mock_interview_eli", "mock_interview", "Mock Interview — Eli Bryant",
         _at(2026, 4, 22, 17, 0), "single_student", "eli.bryant@gmail.com", None),
        ("mock_interview_riley", "mock_interview", "Mock Interview — Riley Simmons",
         _at(2026, 5, 14, 17, 0), "single_student", "riley.simmons@gmail.com", None),
        ("mock_interview_naomi", "mock_interview", "Mock Interview — Naomi Hayes",
         _at(2026, 5, 28, 17, 0), "single_student", "naomi.hayes@protonmail.com", None),
        ("code_review_apr28", "code_review", "Code Review — FSWD-46 Capstones",
         _at(2026, 4, 28, 16, 0), "fswd46_alumni", None, None),
        ("code_review_may30", "code_review", "Code Review — FSWD-47 Mid-cohort Projects",
         _at(2026, 5, 30, 16, 0), "cohort", None, None),
        ("fswd48_kickoff_prep", "fswd48_kickoff_prep", "FSWD-48 Kickoff Prep — Curriculum Walkthrough",
         _at(2026, 5, 26, 11, 0), "staff", None, None),
    ]
    for slug, key, title, dt, kind, invitee, alt in one_on_one_specs:
        plans.append(MeetingPlan(
            slug=slug,
            topic_key=key,
            title_override=title,
            cohort=None,
            start=dt,
            duration_minutes=30 if kind in ("single_student", "single_ta") else 60,
            invitee_kind=kind,
            invitee_count=1 if kind in ("single_student", "single_ta") else None,
            alt_host_keys=[alt] if alt else [],
            polls_enabled=False,
            has_recording=(kind not in ("single_student", "single_ta")),
        ))

    # Trashed meetings — surface in /meeting/trashcan/list
    trashed = [
        ("trash_resched_w3", "fswd_w3_c1",
         "FSWD-47 Wk 3 Class — RESCHEDULED (wrong start time)",
         _at(2026, 4, 22, 17, 0), "fswd_47", 90),
        ("trash_oh_cancelled", "office_hours",
         "Office Hours — Cancelled (Sarah out sick)",
         _at(2026, 4, 17, 13, 0), "fswd_47", 60),
        ("trash_old_fswd45_oh", "office_hours",
         "FSWD-45 Office Hours — Archived",
         _at(2026, 3, 20, 13, 0), "fswd_46", 60),
        ("trash_test_meeting", "team_standup",
         "Lumen Ops Sync — Cancelled (conflict)",
         _at(2026, 4, 28, 11, 0), None, 30),
        ("trash_dup_calendar", "team_standup",
         "Duplicate calendar pull — Standup (delete)",
         _at(2026, 5, 1, 9, 0), None, 30),
        ("trash_draft_w1", "fswd_w1_c1",
         "FSWD-47 Kickoff (rescheduled draft)",
         _at(2026, 4, 5, 18, 0), "fswd_47", 90),
        ("trash_old_alumni", "alumni_panel",
         "FSWD-44 Alumni Reunion — Archived",
         _at(2026, 3, 14, 18, 0), "fswd_46", 75),
        ("trash_dup_capstone", "capstone_demo",
         "FSWD-46 Capstone Day 1 — Duplicate",
         _at(2026, 4, 6, 17, 0), "fswd_46", 120),
        ("trash_test_zoom", "team_standup",
         "Hiring Pipeline Review — Rescheduled",
         _at(2026, 4, 12, 15, 0), None, 30),
        ("trash_demo_meeting", "info_session",
         "FSWD-48 Info Session — Cancelled (low signups)",
         _at(2026, 4, 8, 12, 0), None, 60),
        ("trash_cancelled_guest", "guest_devops",
         "Guest Lecture — Cancelled (speaker unavailable)",
         _at(2026, 4, 17, 19, 0), "fswd_47", 75),
        ("trash_misnamed_class", "fswd_w2_c1",
         "FSWD-47 Wk2 Class 1 — Renamed (delete this row)",
         _at(2026, 4, 13, 18, 0), "fswd_47", 90),
    ]
    for slug, key, title, dt, cohort, dur in trashed:
        plans.append(MeetingPlan(
            slug=slug,
            topic_key=key,
            title_override=title,
            cohort=cohort,
            start=dt,
            duration_minutes=dur,
            is_in_trash=True,
            has_recording=False,
            polls_enabled=False,
        ))

    return plans
