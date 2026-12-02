"""Aggregate API router."""

from fastapi import APIRouter

from app.api import (
    agreements,
    comments,
    dbchangelog,
    files,
    folders,
    health,
    fill_sign_placements,
    pdf_annotations,
    pdf_edits,
    pdf_export,
    pdf_fonts,
    pdf_layout,
    schema,
    seed,
    shared_with_me,
    sign,
    signatures,
    sql,
    state,
    state_v2,
    templates,
    welcome,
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
api_router.include_router(files.router)
api_router.include_router(folders.router)
api_router.include_router(pdf_edits.router)
api_router.include_router(pdf_annotations.router)
api_router.include_router(pdf_layout.router)
api_router.include_router(pdf_fonts.router)
api_router.include_router(pdf_export.router)
api_router.include_router(fill_sign_placements.router)
api_router.include_router(agreements.router)
api_router.include_router(welcome.router)
api_router.include_router(users.router)
api_router.include_router(signatures.router)
api_router.include_router(templates.router)
api_router.include_router(sign.router)
api_router.include_router(shared_with_me.router)
api_router.include_router(comments.router)
