"""Pydantic v2 schemas for versioned career profiles, skills, projects, and certifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CareerProfileUpdate(BaseModel):
    degree: str = Field(min_length=1, max_length=120)
    discipline: str = Field(min_length=1, max_length=200)
    specialization: str | None = Field(default=None, max_length=200)
    institution: str = Field(min_length=1, max_length=255)
    country: str = Field(default="India", min_length=1, max_length=100)
    graduation_year: int = Field(ge=2024, le=2036)
    cgpa: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("10.00"))
    cgpa_scale: Decimal = Field(default=Decimal("10.00"), ge=Decimal("4.00"), le=Decimal("100.00"))
    confirm_cgpa_current: bool = False
    current_academic_year: str | None = Field(default=None, max_length=64)
    semester: str | None = Field(default=None, max_length=64)
    availability_window: str | None = Field(default=None, max_length=200)
    preferred_internship_duration: str | None = Field(default=None, max_length=120)
    work_authorization: str | None = Field(default=None, max_length=200)
    nationality: str | None = Field(default="India", max_length=100)
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_preference: Literal["remote_only", "remote_first", "hybrid_ok", "onsite_ok"] = (
        "remote_first"
    )
    primary_language: str | None = Field(default="Python", max_length=64)
    dsa_language: str | None = Field(default="C++", max_length=64)
    technical_interests: list[str] = Field(default_factory=list)
    portfolio_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    linkedin_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=120)
    change_note: str | None = Field(default=None, max_length=300)


class CareerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    profile_version: int
    is_current: bool
    degree: str
    discipline: str
    specialization: str | None
    institution: str
    country: str
    graduation_year: int
    cgpa: Decimal | None
    cgpa_scale: Decimal
    cgpa_last_confirmed_at: datetime | None
    current_academic_year: str | None
    semester: str | None
    availability_window: str | None
    preferred_internship_duration: str | None
    work_authorization: str | None
    nationality: str | None
    preferred_roles: list[str]
    preferred_locations: list[str]
    remote_preference: str
    primary_language: str | None
    dsa_language: str | None
    technical_interests: list[str]
    portfolio_url: str | None
    github_url: str | None
    linkedin_url: str | None
    contact_email: str | None
    contact_phone: str | None
    city: str | None
    change_note: str | None
    created_at: datetime
    updated_at: datetime


class SkillCreate(BaseModel):
    skill_name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="technical", max_length=64)
    proficiency: Literal["beginner", "intermediate", "advanced", "expert"] = "intermediate"
    evidence_url: str | None = Field(default=None, max_length=500)
    verified: bool = False


class SkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill_name: str
    category: str
    proficiency: str
    evidence_url: str | None
    verified: bool
    updated_at: datetime


class ProjectCreate(BaseModel):
    project_name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    technologies: list[str] = Field(default_factory=list)
    repository_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    evidence_status: Literal["verified", "unverified", "draft"] = "unverified"


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_name: str
    description: str
    technologies: list[str]
    repository_url: str | None
    portfolio_url: str | None
    evidence_status: str
    updated_at: datetime


class CertificationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    issuer: str = Field(min_length=1, max_length=200)
    issued_date: str | None = Field(default=None, max_length=32)
    credential_url: str | None = Field(default=None, max_length=500)
    verified: bool = False


class CertificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    issuer: str
    issued_date: str | None
    credential_url: str | None
    verified: bool
    updated_at: datetime


class FullCareerProfileResponse(BaseModel):
    profile: CareerProfileResponse
    total_versions: int
    skills: list[SkillResponse]
    projects: list[ProjectResponse]
    certifications: list[CertificationResponse]
