"""Export all SQLAlchemy ORM models so Alembic autogenerate discovers every table."""

from app.core.database import Base
from app.models.application import Application, ApplicationAnswer, ApplicationEvent
from app.models.assessment import EligibilityAssessment, FundingAssessment
from app.models.evidence import CareerEvidence
from app.models.governance import AuditLog, AuthorizationPolicy, AutomationJob
from app.models.integration import ConnectedAccount, DeviceToken, Notification, RecruiterMessage
from app.models.opportunity import Opportunity, OpportunityRequirement, OpportunitySource
from app.models.profile import CareerProfile, Certification, Project, Resume, Skill
from app.models.user import User, UserSession

__all__ = [
    "Application",
    "ApplicationAnswer",
    "ApplicationEvent",
    "AuditLog",
    "AuthorizationPolicy",
    "AutomationJob",
    "Base",
    "CareerEvidence",
    "CareerProfile",
    "Certification",
    "ConnectedAccount",
    "DeviceToken",
    "EligibilityAssessment",
    "FundingAssessment",
    "Notification",
    "Opportunity",
    "OpportunityRequirement",
    "OpportunitySource",
    "Project",
    "RecruiterMessage",
    "Resume",
    "Skill",
    "User",
    "UserSession",
]
