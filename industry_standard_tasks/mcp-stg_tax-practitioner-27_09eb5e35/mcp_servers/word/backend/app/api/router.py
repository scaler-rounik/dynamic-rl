"""Aggregate API router."""

from fastapi import APIRouter

from app.api import (
    auth,
    blocks,
    bookmarks,
    comments,
    dbchangelog,
    document_links,
    document_shares,
    document_versions,
    documents,
    export,
    folders,
    health,
    import_doc,
    schema,
    seed,
    sql,
    state,
    state_v2,
    status,
    users,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(state.router)
api_router.include_router(schema.router)
api_router.include_router(users.router)
api_router.include_router(folders.router)
api_router.include_router(documents.router)
api_router.include_router(blocks.router)
api_router.include_router(comments.router)
api_router.include_router(document_shares.router)
api_router.include_router(document_links.router)
api_router.include_router(bookmarks.router)
api_router.include_router(document_versions.router)
api_router.include_router(export.router)
api_router.include_router(import_doc.router)
api_router.include_router(state_v2.router)
api_router.include_router(sql.router)
api_router.include_router(dbchangelog.router)
api_router.include_router(health.router)
api_router.include_router(status.router)
api_router.include_router(seed.router)
