"""Pydantic v2 schemas for Phase 8: Android PWA + Firebase Cloud Messaging Notifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationEventType = Literal[
    "NEW_OPPORTUNITY",
    "APPLICATION_SUBMITTED",
    "ACTION_REQUIRED",
    "APPROVAL_REQUIRED",
    "RECRUITER_REPLY",
    "INTERVIEW_INVITATION",
    "ASSESSMENT_INVITE",
    "OFFER_SELECTION",
    "DEADLINE_REMINDER",
    "AUTOMATION_ERROR",
]

DeliveryStatus = Literal[
    "PENDING",
    "DELIVERED",
    "PARTIAL_FAILURE",
    "FAILED",
    "LOGGED_LOCAL_ONLY",
    "NO_ACTIVE_DEVICE",
    "SKIPPED_BY_PREFERENCE",
]

DevicePlatform = Literal["android_pwa", "web_pwa", "android"]


class NotificationPreferences(BaseModel):
    new_opportunity: bool = True
    application_submitted: bool = True
    action_required: bool = True
    approval_required: bool = True
    recruiter_reply: bool = True
    interview_invitation: bool = True
    assessment_invite: bool = True
    offer_selection: bool = True
    deadline_reminder: bool = True
    automation_error: bool = True
    lock_screen_redact_employer: bool = True
    quiet_hours_enabled: bool = False
    quiet_hours_start_utc: int = Field(default=22, ge=0, le=23)
    quiet_hours_end_utc: int = Field(default=7, ge=0, le=23)


class DeviceTokenRegisterRequest(BaseModel):
    fcm_token: str = Field(min_length=20, max_length=512)
    platform: DevicePlatform = "android_pwa"
    device_label: str | None = Field(default="Android Chrome PWA", max_length=120)
    preferences: NotificationPreferences = Field(default_factory=NotificationPreferences)


class DevicePreferencesUpdateRequest(BaseModel):
    device_label: str | None = Field(default=None, max_length=120)
    active: bool | None = None
    preferences: NotificationPreferences


class DeviceTokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    platform: str
    token_fingerprint: str
    device_label: str | None
    active: bool
    preferences: dict
    last_used_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    notification_type: str
    title: str
    message: str
    push_title: str | None
    push_body: str | None
    deep_link: str | None
    resource_type: str | None
    resource_id: str | None
    delivery_status: str
    delivery_attempts: int
    last_delivery_error: str | None
    provider_message_id: str | None
    is_sample: bool
    sent_at: datetime | None
    read_at: datetime | None
    created_at: datetime


class NotificationSystemStatusResponse(BaseModel):
    fcm_configured: bool
    vapid_public_key_configured: bool
    fcm_project_id_configured: bool
    active_devices_count: int
    unread_count: int
    failed_count: int
    pwa_only_channel: Literal[True] = True
    lock_screen_privacy_enforced: Literal[True] = True
    authorization_mutation_allowed: Literal[False] = False
    outbound_email_enabled: Literal[False] = False
    real_portal_submission_enabled: Literal[False] = False
    setup_guide_path: str = "docs/FIREBASE_FCM_SETUP.md"


class TestPushRequest(BaseModel):
    event_type: NotificationEventType = "INTERVIEW_INVITATION"
    employer_name: str | None = Field(default="MockCorp Labs", max_length=120)
    deep_link: str = Field(default="/inbox", max_length=250)


class ProactiveScanResponse(BaseModel):
    deadlines_emitted: int
    opportunities_emitted: int
    notifications: list[NotificationResponse]
    note: str
