"""Pytest fixtures running against the live PostgreSQL database with clean table isolation."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

# Set testing environment before importing settings/app
os.environ["APP_ENV"] = "testing"

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.main import create_app


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    """Truncate user-mutable tables between tests while preserving schema & migrations."""
    get_settings.cache_clear()
    yield
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    application_events,
                    application_answers,
                    applications,
                    eligibility_assessments,
                    funding_assessments,
                    opportunity_requirements,
                    opportunities,
                    opportunity_sources,
                    recruiter_messages,
                    connected_accounts,
                    notifications,
                    device_tokens,
                    audit_logs,
                    automation_jobs,
                    authorization_policies,
                    resumes,
                    career_evidence,
                    certifications,
                    projects,
                    skills,
                    career_profiles,
                    user_sessions,
                    users
                RESTART IDENTITY CASCADE
                """
            )
        )


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
