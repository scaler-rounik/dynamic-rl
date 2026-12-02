"""Aggregate API router for all endpoints."""

from fastapi import APIRouter

from app.api import (
    auth,
    cell_changes,
    sync,
    cells,
    comments,
    conditional_formatting,
    dbchangelog,
    exports,
    folders,
    health,
    imports,
    links,
    named_ranges,
    notes,
    schema,
    shares,
    sheets,
    sql,
    state,
    state_v2,
    stock_images,
    users,
    versions,
    workbooks,
)

api_router = APIRouter()

# Health check
api_router.include_router(health.router)

# State export/restore
api_router.include_router(state.router)

# Authentication
api_router.include_router(auth.router)

# Core entities
api_router.include_router(users.router)
api_router.include_router(folders.router)
# Import/Export registered before workbooks so /workbooks/import matches before /{workbook_id}
api_router.include_router(imports.router)
api_router.include_router(exports.router)
api_router.include_router(workbooks.router)
api_router.include_router(sheets.router)

# Cell data
api_router.include_router(cells.router)

# Conditional formatting
api_router.include_router(conditional_formatting.router)

# Named ranges
api_router.include_router(named_ranges.router)

# Comments
api_router.include_router(comments.router)

# Notes
api_router.include_router(notes.router)

# Sharing
api_router.include_router(shares.router)
api_router.include_router(links.router)

# Versions
api_router.include_router(versions.router)

# Database changelog
api_router.include_router(dbchangelog.router)

# Stock Images
api_router.include_router(stock_images.router)

# Cell changes (Show Changes panel)
api_router.include_router(cell_changes.router)

# Grading
# Schema
api_router.include_router(schema.router)

# SQL execution
api_router.include_router(sql.router)

# State v2
api_router.include_router(state_v2.router)

# Inter-app sync
api_router.include_router(sync.router)

