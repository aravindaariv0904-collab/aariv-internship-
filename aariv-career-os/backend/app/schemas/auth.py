"""Pydantic v2 schemas for authentication and session management."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="Aravind", min_length=1, max_length=160)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class SessionInfoResponse(BaseModel):
    session_id: uuid.UUID
    expires_at: datetime
    active_sessions_count: int


class AuthResponse(BaseModel):
    user: UserResponse
    session: SessionInfoResponse


class MessageResponse(BaseModel):
    message: str
