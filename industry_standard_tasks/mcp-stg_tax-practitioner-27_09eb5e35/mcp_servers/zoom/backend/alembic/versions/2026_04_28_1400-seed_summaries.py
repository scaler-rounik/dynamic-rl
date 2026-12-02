"""seed_summaries

Revision ID: seed_summaries_001
Revises: seed_more_meetings_001
Create Date: 2026-04-28 14:00:00.000000

Seeds 15 summaries with quick_recap / next_steps / summary sections for host id=1.
Idempotent via INSERT OR IGNORE on primary key.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_summaries_001"
down_revision: Union[str, None] = "seed_more_meetings_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (id, topic, meeting_uuid, started_at, duration_seconds, summary_text, next_steps, created_at)
_SUMMARIES = [
    (
        1,
        "Harsh Kumar's Zoom Meeting",
        "94332138032",
        "2026-04-28 08:30:00",
        3600,
        "The team discussed the current sprint status and identified two blockers related to the payment gateway integration. Harsh confirmed the API keys would be rotated by EOD. Ajay raised concerns about the QA environment being out of sync with staging.",
        "Harsh to rotate API keys by EOD. Ajay to sync QA environment with staging branch. Schedule follow-up on payment gateway blocker for Thursday.",
        "2026-04-28 08:03:00",
    ),
    (
        2,
        "Team Weekly Sync",
        "91054723816",
        "2026-04-25 10:00:00",
        2700,
        "Weekly sync covered product roadmap updates, design review for the dashboard redesign, and engineering bandwidth planning for Q2. The team agreed to defer the notification module to Q3 due to resource constraints.",
        "Product to share updated roadmap doc by Monday. Design to deliver dashboard mockups by Wednesday. Engineering lead to confirm Q2 capacity by Friday.",
        "2026-04-25 10:45:00",
    ),
    (
        3,
        "Q2 Planning Session",
        "82947361058",
        "2026-04-22 14:00:00",
        5400,
        "Comprehensive Q2 planning session covering OKR alignment, feature prioritization, and resource allocation. Three major initiatives were greenlit: the new onboarding flow, analytics dashboard v2, and mobile push notifications. Budget constraints require deferring two lower-priority items.",
        "All team leads to submit resource requirements by April 30. Product to finalize OKR document and share with stakeholders. Engineering to break down greenlit initiatives into epics.",
        "2026-04-22 15:30:00",
    ),
    (
        4,
        "Product Demo - Client Review",
        "73861940527",
        "2026-04-21 11:00:00",
        3000,
        "Demonstrated the latest build of the analytics module to the client. The client expressed satisfaction with the filtering capabilities but requested additional export formats (PDF and CSV). Two UX feedback items were noted regarding the date picker behavior on mobile.",
        "Engineering to add PDF and CSV export options by next sprint. UX to investigate mobile date picker issue and propose fix. Schedule follow-up demo for May 5.",
        "2026-04-21 11:50:00",
    ),
    (
        5,
        "Sprint Retrospective",
        "64829103756",
        "2026-04-18 16:00:00",
        2400,
        "Sprint 14 retrospective highlighted strong collaboration between design and engineering. Key wins: shipped the user profile redesign and resolved the long-standing session timeout bug. Areas for improvement: PR review turnaround time (avg 3 days, target 1 day) and clearer acceptance criteria on tickets.",
        "Engineering manager to set up PR review SLA and track in weekly metrics. Product to add acceptance criteria template to ticket workflow. Plan knowledge-sharing session on the new auth flow next sprint.",
        "2026-04-18 16:40:00",
    ),
    (
        6,
        "Onboarding - New Team Member",
        "57394028163",
        "2026-04-17 09:00:00",
        5400,
        "Onboarding session for the new frontend engineer. Covered codebase architecture, development environment setup, branching strategy, and team rituals. The new hire had several questions about the deployment pipeline which were addressed with a live walkthrough of the CI/CD setup.",
        "New hire to complete environment setup checklist by April 19. Buddy to schedule pair programming sessions for the first two weeks. Share access to internal documentation portal.",
        "2026-04-17 10:30:00",
    ),
    (
        7,
        "Design Review - Mobile App",
        "48291057364",
        "2026-04-15 13:00:00",
        2700,
        "Design review for the mobile app v2.1 update. Reviewed home screen redesign, updated navigation patterns, and the new notification center. Feedback focused on accessibility concerns around color contrast ratios and touch target sizes on the action sheet.",
        "Design to revise color palette to meet WCAG AA standards. Engineering to audit touch target sizes against 44pt minimum. Re-review scheduled for April 22.",
        "2026-04-15 13:45:00",
    ),
    (
        8,
        "Security Audit Debrief",
        "39182064753",
        "2026-04-14 15:00:00",
        3600,
        "Debriefed on the results of the third-party security audit. Two critical findings (IDOR vulnerability in the API and missing rate limiting on auth endpoints) and four medium severity findings were presented. Remediation timeline and ownership were assigned.",
        "Backend team to patch IDOR vulnerability by April 21. DevOps to implement rate limiting on auth endpoints within 48 hours. All medium findings to be resolved before next release.",
        "2026-04-14 16:00:00",
    ),
    (
        9,
        "Marketing & Product Sync",
        "27384910562",
        "2026-04-11 10:30:00",
        1800,
        "Aligned marketing and product on the upcoming feature launch campaign. Discussed messaging strategy, launch timeline, and in-app announcement placement. Marketing requested a feature explainer video and updated help center articles before the launch date.",
        "Product to provide feature brief to marketing by April 15. Content team to draft help center articles by April 18. Marketing to share campaign brief for product review by April 20.",
        "2026-04-11 11:00:00",
    ),
    (
        10,
        "Infrastructure Cost Review",
        "19283746510",
        "2026-04-10 11:00:00",
        2700,
        "Reviewed cloud infrastructure costs for Q1. Total spend exceeded budget by 12% primarily due to unoptimized Lambda invocations and over-provisioned RDS instances. Three immediate cost optimization actions were agreed upon that are expected to reduce monthly spend by ~18%.",
        "DevOps to right-size RDS instances by April 17. Backend team to audit and optimize Lambda cold start behavior. Finance to update Q2 budget forecast based on projected savings.",
        "2026-04-10 11:45:00",
    ),
    (
        11,
        "Customer Feedback Session",
        "93847261504",
        "2026-04-08 14:00:00",
        3000,
        "Conducted a structured feedback session with five enterprise customers. Recurring themes included the need for bulk import functionality, better API documentation, and a dedicated customer success portal. Two customers flagged performance issues during peak hours.",
        "Product to add bulk import to Q2 roadmap. Developer relations to audit and update API documentation. Engineering to investigate peak-hour performance degradation and share findings by April 15.",
        "2026-04-08 15:00:00",
    ),
    (
        12,
        "Engineering Hiring Panel",
        "84736251049",
        "2026-04-07 16:00:00",
        2400,
        "Panel debrief for two senior engineering candidates. Candidate A demonstrated strong systems design skills but lacked depth in distributed caching. Candidate B showed excellent problem-solving under time pressure and strong cultural alignment. Panel consensus leaned toward extending an offer to Candidate B.",
        "HR to prepare offer letter for Candidate B by April 9. Hiring manager to send feedback to Candidate A. Update job posting to reflect the filled position.",
        "2026-04-07 16:40:00",
    ),
    (
        13,
        "API Integration Workshop",
        "75624819304",
        "2026-04-04 10:00:00",
        7200,
        "Full-day workshop on third-party API integrations covering Stripe, Twilio, and SendGrid. Teams worked through authentication flows, webhook handling, error retry strategies, and local testing approaches. Common pitfalls and production readiness checklist were documented.",
        "Engineering to create integration testing guide based on workshop outcomes. DevOps to set up dedicated webhook relay for local development. Architecture to review and approve the retry strategy document.",
        "2026-04-04 12:00:00",
    ),
    (
        14,
        "Data Privacy Compliance Review",
        "66513728403",
        "2026-04-02 09:00:00",
        5400,
        "Reviewed current data handling practices against GDPR and CCPA requirements with the legal team. Data retention policies were found to be non-compliant in three areas: analytics event logs, session recordings, and third-party data sharing agreements. An action plan was drafted.",
        "Legal to circulate updated data retention policy draft by April 10. Engineering to implement automated data deletion jobs for analytics logs. DPO to review third-party data sharing agreements and flag changes needed.",
        "2026-04-02 10:30:00",
    ),
    (
        15,
        "Q1 Business Review",
        "57402836195",
        "2026-03-31 14:00:00",
        5400,
        "Q1 business review covered revenue performance (103% of target), user growth (82k MAU, up 14% QoQ), churn analysis, and competitive landscape updates. Engineering velocity was highlighted as a key growth driver. One enterprise deal lost to a competitor due to missing SSO support.",
        "Sales to add SSO as a blocker flag in CRM for all enterprise pipeline deals. Product to prioritize SSO implementation for Q2. Finance to share updated annual forecast before April 7 board meeting.",
        "2026-03-31 15:30:00",
    ),
]

# (summary_id, section_type, title, body, order_index)
def _sections(s_id: int, recap: str, next_steps: str, summary_title: str, summary_body: str) -> list[tuple]:  # type: ignore[type-arg]
    return [
        (s_id * 10 + 1, s_id, "quick_recap",  "Quick recap",  recap,        0),
        (s_id * 10 + 2, s_id, "next_steps",   "Next steps",   next_steps,   1),
        (s_id * 10 + 3, s_id, "summary",      summary_title,  summary_body, 2),
    ]

_SUMMARY_SECTION_EXTRA = {
    1:  ("Incomplete Meeting Transcript Summary",
         "The transcript appears to be fragmented and lacks clear context or substantial content for summarization. The conversation seems to involve Harsh and Ajay discussing something related to 'Gap' and a recording, but the specific details are unclear due to the incomplete nature of the transcript. Without more coherent information, it's not possible to provide a meaningful summary that would be helpful to someone who missed the meeting."),
    2:  ("Weekly Team Update",
         "The team is aligned on Q2 priorities. The dashboard redesign is on track for design handoff. Notification module deferred with stakeholder agreement. Overall morale and cross-functional collaboration rated positively."),
    3:  ("Q2 Initiatives Overview",
         "Three strategic initiatives were greenlit after alignment with leadership. Onboarding flow and analytics dashboard are high-priority. Mobile push notifications will follow in mid-Q2. Two deferred items flagged for Q3 re-evaluation."),
    4:  ("Client Demo Outcomes",
         "Client engagement was high. Export functionality gap identified as the key action item. Mobile UX improvements will enhance client satisfaction significantly. Follow-up demo booked to showcase resolved items."),
    5:  ("Sprint 14 Retrospective Summary",
         "The sprint delivered meaningful user-facing improvements. Process gaps in PR review and ticket clarity are being addressed systematically. Team morale is positive heading into Sprint 15."),
    6:  ("New Hire Onboarding Summary",
         "Onboarding covered all essential areas. The new engineer is equipped to contribute from day one. Buddy program and pair programming sessions will accelerate ramp-up over the next two weeks."),
    7:  ("Mobile Design Review Outcomes",
         "The design direction for v2.1 is solid. Accessibility improvements are the primary gate for approval. Once contrast and touch targets are revised, the designs will be ready for engineering handoff."),
    8:  ("Security Remediation Plan",
         "Critical vulnerabilities have clear owners and tight timelines. Rate limiting will be the first item addressed given exploitability. All findings are tracked in the security backlog with SLAs defined."),
    9:  ("Launch Campaign Alignment",
         "Marketing and product are now aligned on messaging and timeline. Content deliverables are scoped and assigned. The campaign is on track for the planned launch date pending final product sign-off."),
    10: ("Infrastructure Optimization Plan",
         "Cost overrun is primarily operational, not structural. The three agreed optimizations are low-risk and high-impact. Expected savings of ~18% will bring Q2 spend within budget."),
    11: ("Customer Feedback Action Plan",
         "Enterprise customer feedback is now captured in the product roadmap. Bulk import and API documentation improvements address the highest-frequency requests. Performance investigation is underway."),
    12: ("Hiring Decision Summary",
         "Panel reached consensus on Candidate B. The decision was based on problem-solving strength and team fit. Offer preparation is in progress. The role is expected to be filled by April 15."),
    13: ("API Integration Best Practices",
         "Workshop participants gained hands-on experience with three key integrations. The retry strategy and testing guide will become part of the engineering handbook. Local development improvements will reduce integration friction significantly."),
    14: ("Compliance Gap Remediation",
         "Three non-compliant data handling areas identified and assigned. Automated deletion jobs will address the highest-risk gap. Legal review of third-party agreements is the critical path item."),
    15: ("Q1 Business Performance Summary",
         "Q1 exceeded revenue targets with strong MAU growth. Missing SSO support cost one enterprise deal and has been elevated to Q2 priority. Overall business health is strong heading into Q2."),
}


def upgrade() -> None:
    conn = op.get_bind()

    # Delete old single-row seed if present so we can replace cleanly
    conn.execute(text("DELETE FROM summary_sections WHERE summary_id = 1"))
    conn.execute(text("DELETE FROM summaries WHERE id = 1"))

    for row in _SUMMARIES:
        (sid, topic, uuid, started_at, duration, summary_text, next_steps, created_at) = row
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO summaries (
                    id, host_id, topic, meeting_uuid, meeting_id,
                    template, summary_language,
                    summary_text, next_steps,
                    duration_seconds, started_at,
                    in_trash, created_at, updated_at
                ) VALUES (
                    :id, 1, :topic, :uuid,
                    (SELECT id FROM meetings WHERE meeting_id = :uuid),
                    'general_template', 'en',
                    :summary_text, :next_steps,
                    :duration, :started_at,
                    0, :created_at, :created_at
                )
                """
            ),
            {
                "id": sid,
                "topic": topic,
                "uuid": uuid,
                "summary_text": summary_text,
                "next_steps": next_steps,
                "duration": duration,
                "started_at": started_at,
                "created_at": created_at,
            },
        )

    for row in _SUMMARIES:
        sid = row[0]
        recap = row[5]
        next_steps_text = row[6]
        sec_title, sec_body = _SUMMARY_SECTION_EXTRA[sid]
        for (sec_id, summary_id, sec_type, title, body, order_idx) in _sections(sid, recap, next_steps_text, sec_title, sec_body):
            conn.execute(
                text(
                    """
                    INSERT OR IGNORE INTO summary_sections (
                        id, summary_id, section_type, title, body, order_index
                    ) VALUES (
                        :id, :summary_id, :sec_type, :title, :body, :order_idx
                    )
                    """
                ),
                {
                    "id": sec_id,
                    "summary_id": summary_id,
                    "sec_type": sec_type,
                    "title": title,
                    "body": body,
                    "order_idx": order_idx,
                },
            )


def downgrade() -> None:
    conn = op.get_bind()
    ids = [r[0] for r in _SUMMARIES]
    conn.execute(text(f"DELETE FROM summary_sections WHERE summary_id IN ({','.join(str(i) for i in ids)})"))
    conn.execute(text(f"DELETE FROM summaries WHERE id IN ({','.join(str(i) for i in ids)})"))
