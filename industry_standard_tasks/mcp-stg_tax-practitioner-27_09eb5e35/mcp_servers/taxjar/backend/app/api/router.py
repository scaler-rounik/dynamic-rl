"""Aggregate API router."""

from fastapi import APIRouter

from app.api import account, csv_imports, dashboard, dbchangelog, health, payments, reports, schema, seed, state, state_v2, sql, summary, transactions

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(account.router)
api_router.include_router(dashboard.router)
api_router.include_router(dashboard.nexus_router)
api_router.include_router(summary.router)
api_router.include_router(health.status_router)
api_router.include_router(state.router)
api_router.include_router(state_v2.router)
api_router.include_router(seed.router)
api_router.include_router(dbchangelog.router)
api_router.include_router(csv_imports.router)
api_router.include_router(payments.router)
api_router.include_router(transactions.router)
api_router.include_router(reports.router)
api_router.include_router(sql.router)
api_router.include_router(schema.router)
