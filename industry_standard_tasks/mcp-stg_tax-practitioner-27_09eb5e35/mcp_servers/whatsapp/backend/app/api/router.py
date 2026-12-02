"""Aggregate API router."""

from fastapi import APIRouter

from app.api import (
    broadcasts,
    channels,
    chats,
    chats_settings,
    collections,
    communities,
    contacts,
    dbchangelog,
    health,
    labels,
    notifications,
    privacy,
    products,
    quick_replies,
    schema,
    seed,
    sql,
    state,
    state_v2,
    status,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(health.status_router)
api_router.include_router(users.router)
api_router.include_router(chats.router)
api_router.include_router(channels.router)
api_router.include_router(chats_settings.router)
api_router.include_router(contacts.router)
api_router.include_router(privacy.router)
api_router.include_router(notifications.router)
api_router.include_router(status.router)
api_router.include_router(labels.router)
api_router.include_router(products.router)
api_router.include_router(quick_replies.router)
api_router.include_router(broadcasts.router)
api_router.include_router(collections.router)
api_router.include_router(communities.router)
api_router.include_router(state.router)
api_router.include_router(state_v2.router)
api_router.include_router(seed.router)
api_router.include_router(dbchangelog.router)
api_router.include_router(sql.router)
api_router.include_router(schema.router)
