"""Aggregate API router."""

from fastapi import APIRouter

from app.api import (
    attachments,
    categories,
    dbchangelog,
    folders,
    health,
    mail_rules,
    mail_settings,
    messages,
    schema,
    search,
    seed,
    settings,
    signatures,
    state,
    state_v2,
    users,
    sql,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(health.status_router)
api_router.include_router(state.router)
api_router.include_router(state_v2.router)
api_router.include_router(seed.router)
api_router.include_router(dbchangelog.router)
api_router.include_router(messages.router)
api_router.include_router(folders.router)
api_router.include_router(users.router)
api_router.include_router(signatures.router)
api_router.include_router(categories.router)
api_router.include_router(settings.router)
api_router.include_router(mail_settings.router)
api_router.include_router(mail_rules.router)
api_router.include_router(attachments.router)
api_router.include_router(search.router)
api_router.include_router(schema.router)
api_router.include_router(sql.router)
