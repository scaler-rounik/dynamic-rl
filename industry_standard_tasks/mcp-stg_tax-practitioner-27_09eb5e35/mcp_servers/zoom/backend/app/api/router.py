"""Aggregate API router."""

from fastapi import APIRouter

from app.api import (
    breakouts,
    dbchangelog,
    employees,
    health,
    meeting_templates,
    meetings,
    recordings,
    schema,
    seed,
    sql,
    state,
    state_v2,
    summaries,
    surveys,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(health.status_router)
api_router.include_router(state.router)
api_router.include_router(state_v2.router)
api_router.include_router(seed.router)
api_router.include_router(dbchangelog.router)
api_router.include_router(sql.router)
api_router.include_router(schema.router)
api_router.include_router(meetings.router)
api_router.include_router(meeting_templates.router)
api_router.include_router(summaries.router)
api_router.include_router(employees.router)
api_router.include_router(recordings.router)
api_router.include_router(users.router)
api_router.include_router(surveys.user_router)
api_router.include_router(surveys.poll_router)
api_router.include_router(surveys.meeting_router)
api_router.include_router(breakouts.router)
