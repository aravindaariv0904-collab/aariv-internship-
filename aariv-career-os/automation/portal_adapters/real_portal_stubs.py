"""Modular Real-Portal Adapter Integration Targets (Explicitly Disabled in Phase 6).

Per Blueprint Section 10 and Phase 6 safety constraints, Greenhouse, Lever, Workday,
and Generic adapters are modular targets that NEVER submit to real employer portals
during Phase 6 mock-portal verification.
"""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlparse

from app.models.profile import Resume
from automation.portal_adapters.base_adapter import (
    BasePortalAdapter,
    PortalApplicationPayload,
    SubmissionAttemptResult,
)


class _DisabledRealPortalAdapter(BasePortalAdapter):
    host_suffixes: tuple[str, ...] = ()

    def supports_url(self, url: str) -> bool:
        host = (urlparse(url.strip()).hostname or "").lower()
        return any(host == s or host.endswith(f".{s}") for s in self.host_suffixes)

    def execute_submission(
        self,
        *,
        payload: PortalApplicationPayload,
        resume: Resume,
        on_step: Callable[[str, dict], None] | None = None,
    ) -> SubmissionAttemptResult:
        return SubmissionAttemptResult(
            outcome="REAL_PORTAL_DISABLED",
            verified_submitted=False,
            reason=(
                f"Adapter '{self.adapter_name}' is disabled for real employer portals during Phase 6. "
                f"Complete mock-portal verification and explicit real-portal review first. ({payload.portal_url})"
            ),
        )


class GreenhouseAdapter(_DisabledRealPortalAdapter):
    adapter_name = "greenhouse_adapter"
    host_suffixes = ("greenhouse.io",)


class LeverAdapter(_DisabledRealPortalAdapter):
    adapter_name = "lever_adapter"
    host_suffixes = ("lever.co",)


class WorkdayAdapter(_DisabledRealPortalAdapter):
    adapter_name = "workday_adapter"
    host_suffixes = ("myworkdayjobs.com",)


class GenericAdapter(BasePortalAdapter):
    adapter_name = "generic_adapter"

    def supports_url(self, url: str) -> bool:
        return True

    def execute_submission(
        self,
        *,
        payload: PortalApplicationPayload,
        resume: Resume,
        on_step: Callable[[str, dict], None] | None = None,
    ) -> SubmissionAttemptResult:
        return SubmissionAttemptResult(
            outcome="REAL_PORTAL_DISABLED",
            verified_submitted=False,
            reason=(
                "Unsupported or external portal requires manual handoff; automated submission is "
                f"restricted to verified local mock portals in Phase 6 ({payload.portal_url})."
            ),
        )
