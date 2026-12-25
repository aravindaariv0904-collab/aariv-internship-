"""Dashboard summary queries strictly backed by PostgreSQL (zero synthetic metrics)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.assessment import EligibilityAssessment
from app.models.governance import AuditLog, AuthorizationPolicy, AutomationJob
from app.models.opportunity import Opportunity
from app.models.profile import CareerProfile
from app.models.user import User
from app.schemas.dashboard import (
    AutomationHealthSummary,
    DashboardMetrics,
    DashboardSummaryResponse,
)
from app.schemas.governance import AuditLogResponse


def build_dashboard_summary(db: Session, user: User) -> DashboardSummaryResponse:
    now = datetime.now(UTC)
    in_7_days = now + timedelta(days=7)

    total_opps = db.scalar(select(func.count(Opportunity.id))) or 0
    verified_opps = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.authenticity_status == "VERIFIED"
            )
        )
        or 0
    )
    eligible_opps = (
        db.scalar(
            select(func.count(func.distinct(EligibilityAssessment.opportunity_id))).where(
                EligibilityAssessment.user_id == user.id,
                EligibilityAssessment.overall_status == "PASS",
            )
        )
        or 0
    )

    apps_submitted = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.status.in_(["SUBMITTED", "ASSESSMENT", "INTERVIEW", "OFFER", "REJECTED"]),
            )
        )
        or 0
    )
    apps_awaiting = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.status == "SUBMITTED",
            )
        )
        or 0
    )
    interviews = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.status == "INTERVIEW",
            )
        )
        or 0
    )
    offers = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.status == "OFFER",
            )
        )
        or 0
    )
    rejections = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.status == "REJECTED",
            )
        )
        or 0
    )
    upcoming_deadlines = (
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.deadline.is_not(None),
                Opportunity.deadline >= now,
                Opportunity.deadline <= in_7_days,
            )
        )
        or 0
    )

    policy = db.scalar(
        select(AuthorizationPolicy)
        .where(AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True))
        .order_by(desc(AuthorizationPolicy.policy_version))
    )
    last_discovery = db.scalar(
        select(AutomationJob.completed_at)
        .where(
            AutomationJob.user_id == user.id,
            AutomationJob.job_type == "DISCOVERY",
            AutomationJob.status == "COMPLETED",
        )
        .order_by(desc(AutomationJob.completed_at))
        .limit(1)
    )
    failed_jobs = (
        db.scalar(
            select(func.count(AutomationJob.id)).where(
                AutomationJob.user_id == user.id,
                AutomationJob.status == "FAILED",
            )
        )
        or 0
    )
    retry_jobs = (
        db.scalar(
            select(func.count(AutomationJob.id)).where(
                AutomationJob.user_id == user.id,
                AutomationJob.status == "RETRYING",
            )
        )
        or 0
    )

    current_profile = db.scalar(
        select(CareerProfile)
        .where(CareerProfile.user_id == user.id, CareerProfile.is_current.is_(True))
        .order_by(desc(CareerProfile.profile_version))
    )
    recent_logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(desc(AuditLog.timestamp))
        .limit(10)
    ).all()

    return DashboardSummaryResponse(
        metrics=DashboardMetrics(
            total_opportunities=total_opps,
            verified_opportunities=verified_opps,
            eligible_opportunities=eligible_opps,
            applications_submitted=apps_submitted,
            applications_awaiting_response=apps_awaiting,
            interviews=interviews,
            offers=offers,
            rejections=rejections,
            upcoming_deadlines_7d=upcoming_deadlines,
        ),
        automation=AutomationHealthSummary(
            automation_enabled=policy.automation_enabled if policy else False,
            auto_submit_enabled=policy.auto_submit_enabled if policy else False,
            last_successful_discovery_at=last_discovery,
            failed_jobs_count=failed_jobs,
            active_retry_jobs_count=retry_jobs,
            free_tier_notice=(
                "Free-tier cloud hosting does not guarantee 24/7 uninterrupted workers. "
                "Missed jobs are tracked in PostgreSQL and recovered safely."
            ),
        ),
        profile_version=current_profile.profile_version if current_profile else None,
        cgpa_last_confirmed_at=current_profile.cgpa_last_confirmed_at if current_profile else None,
        recent_activity=[AuditLogResponse.model_validate(log) for log in recent_logs],
    )
