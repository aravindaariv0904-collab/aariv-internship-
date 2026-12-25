"""Phase 9 Step 6 — End-to-End Verification Script for Staging / Production Deployments.

Runs real HTTP end-to-end checks against a deployed AARIV Career OS instance
(or local production-mode Docker container) without leaving test data behind.

Usage:
    python infrastructure/monitoring/staging_e2e_verify.py --base-url https://your-staging.vercel.app
    python infrastructure/monitoring/staging_e2e_verify.py --api-only --base-url http://127.0.0.1:8009
"""

from __future__ import annotations

import argparse
import sys
import time

import httpx


def _check(cond: bool, msg: str) -> None:
    if not cond:
        print(f"[FAIL] {msg}", file=sys.stderr)
        sys.exit(1)
    print(f"[PASS] {msg}")


def run_e2e(base_url: str, *, api_only: bool, expect_https: bool) -> None:
    base = base_url.rstrip("/")
    email = f"staging.e2e.{int(time.time())}@example.com"
    password = "StagingE2E!StrongPassword2029"

    with httpx.Client(base_url=base, timeout=30.0, follow_redirects=True) as client:
        # 1. Public liveness & readiness probes
        live = client.get("/api/v1/health/live")
        _check(live.status_code == 200 and live.json().get("status") == "ok", "GET /api/v1/health/live -> 200 OK")
        _check(live.headers.get("x-content-type-options") == "nosniff", "Security header X-Content-Type-Options=nosniff")
        _check(live.headers.get("x-frame-options") == "DENY", "Security header X-Frame-Options=DENY")
        _check(bool(live.headers.get("x-correlation-id")), "X-Correlation-ID present")
        if expect_https:
            _check("strict-transport-security" in live.headers, "HSTS header present in HTTPS production")

        ready = client.get("/api/v1/health/ready")
        _check(
            ready.status_code == 200
            and ready.json().get("database_connected") is True
            and ready.json().get("pgvector_available") is True,
            "GET /api/v1/health/ready -> PostgreSQL + pgvector healthy",
        )
        if live.json().get("environment") == "production":
            _check(
                ready.json().get("alembic_revision") is None,
                "Public /health/ready masks alembic_revision in production",
            )
            docs_resp = client.get("/docs")
            _check(docs_resp.status_code == 404, "Public /docs disabled in production (404)")

        # 2. Frontend PWA assets (skipped when testing backend container directly with --api-only)
        if not api_only:
            manifest = client.get("/manifest.webmanifest")
            _check(
                manifest.status_code == 200 and manifest.json().get("display") == "standalone",
                "GET /manifest.webmanifest -> standalone PWA manifest",
            )
            sw = client.get("/firebase-messaging-sw.js")
            _check(sw.status_code == 200 and "sanitizeDeepLink" in sw.text, "GET /firebase-messaging-sw.js -> active")
            for route in ("/", "/opportunities", "/inbox", "/notifications", "/settings"):
                r = client.get(route)
                _check(r.status_code == 200, f"GET {route} -> 200 OK")

        # 3. Unauthenticated protection check
        _check(client.get("/api/v1/profile").status_code == 401, "Unauthenticated GET /api/v1/profile -> 401")

        # 4. Register ephemeral E2E user (note: if SINGLE_USER_REGISTRATION_LOCK=true on prod, skip cleanly)
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "full_name": "Staging E2E Verifier"},
        )
        if reg.status_code == 403 and "registration" in reg.text.lower():
            print("[INFO] SINGLE_USER_REGISTRATION_LOCK=true active; stopping authenticated write checks cleanly.")
            return
        _check(reg.status_code == 201, f"POST /api/v1/auth/register -> 201 ({email})")

        try:
            # 5. CSRF cross-origin block
            csrf = client.post("/api/v1/policy/pause", headers={"Origin": "https://evil-attacker.example"})
            _check(csrf.status_code == 403, "Cross-origin CSRF POST /api/v1/policy/pause -> 403 blocked")

            # 6. Live Production Readiness Audit
            audit = client.get("/api/v1/system/readiness-audit")
            _check(audit.status_code == 200, "GET /api/v1/system/readiness-audit -> 200")
            audit_data = audit.json()
            _check(audit_data["real_portal_submission_enabled"] is False, "Real employer portal submission disabled")
            _check(audit_data["outbound_email_enabled"] is False, "Outbound Gmail sending disabled")
            print(f"[INFO] Readiness overall_status={audit_data['overall_status']}, env={audit_data['deployment_environment']}")

            # 7. Deterministic funding engine check
            fund = client.post(
                "/api/v1/funding/calculate",
                json={
                    "currency": "INR",
                    "work_mode": "remote",
                    "country": "India",
                    "internship_type": "aicte",
                    "stipend_is_confirmed": True,
                    "confirmed_stipend": "0",
                    "confirmed_travel_support": "0",
                    "confirmed_accommodation_support": "0",
                    "other_confirmed_support": "0",
                    "flight_cost": "0",
                    "visa_cost": "0",
                    "insurance_cost": "0",
                    "accommodation_cost": "0",
                    "food_cost": "0",
                    "local_transport_cost": "0",
                    "other_mandatory_cost": "0",
                    "travel_coverage_confirmed": False,
                    "accommodation_coverage_confirmed": False,
                    "location_matches_preference": True,
                },
            )
            _check(
                fund.status_code == 200 and fund.json().get("funding_status") == "UNPAID_EXCLUDED",
                "Deterministic funding engine excludes unpaid AICTE internships",
            )

            # 8. Gmail read-only & 403 outbound block
            g_st = client.get("/api/v1/integrations/gmail/status")
            _check(
                g_st.status_code == 200
                and g_st.json().get("read_only_enforced") is True
                and g_st.json().get("outbound_sending_enabled") is False,
                "Gmail status enforces read-only mode",
            )
            seed_in = client.post("/api/v1/inbox/seed-samples")
            _check(seed_in.status_code == 200 and seed_in.json()["synced_count"] == 4, "Sample inbox seeded (is_sample=True)")
            msg_id = seed_in.json()["messages"][0]["id"]
            send_blk = client.post(f"/api/v1/inbox/messages/{msg_id}/send")
            _check(send_blk.status_code == 403, "POST /api/v1/inbox/messages/{id}/send -> 403 hard blocked")

            # 9. Notifications lock-screen privacy check
            n_st = client.get("/api/v1/notifications/status")
            _check(
                n_st.status_code == 200
                and n_st.json().get("lock_screen_privacy_enforced") is True
                and n_st.json().get("authorization_mutation_allowed") is False,
                "Notifications status enforces lock-screen privacy & read-only auth boundary",
            )
        finally:
            # Always delete the ephemeral E2E test user cleanly
            del_r = client.request(
                "DELETE",
                "/api/v1/account",
                json={"confirm_phrase": "DELETE MY AARIV CAREER OS DATA"},
            )
            _check(del_r.status_code == 200, "Ephemeral E2E account cleanly deleted (cascade)")

    print("\nALL STAGING E2E CHECKS PASSED.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run end-to-end staging verification for AARIV Career OS.")
    parser.add_argument("--base-url", required=True, help="Target base URL (e.g. https://your-staging.vercel.app)")
    parser.add_argument("--api-only", action="store_true", help="Skip frontend PWA route checks (backend-only target)")
    args = parser.parse_args()
    run_e2e(args.base_url, api_only=args.api_only, expect_https=args.base_url.lower().startswith("https://"))


if __name__ == "__main__":
    main()
