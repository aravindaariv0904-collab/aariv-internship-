"""Main API v1 router aggregating all domain endpoints."""

from fastapi import APIRouter

from app.api import (
    assessments,
    auth,
    automation,
    dashboard,
    governance,
    health,
    inbox,
    notifications,
    opportunities,
    preparations,
    profile,
    readiness,
    resumes,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(governance.router)
api_router.include_router(dashboard.router)
api_router.include_router(opportunities.router)
api_router.include_router(assessments.router)
api_router.include_router(automation.router)
api_router.include_router(resumes.router)
api_router.include_router(preparations.router)
api_router.include_router(inbox.router)
api_router.include_router(notifications.router)
api_router.include_router(readiness.router)
