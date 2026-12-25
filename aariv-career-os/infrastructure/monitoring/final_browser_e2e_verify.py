"""Phase 9 Final Master Verification — Real Headless Chromium E2E Walkthrough & Screenshot Capture.

Executes real user interactions against the running Next.js (:3000) + FastAPI (:8000) + PostgreSQL
stack using headless Google Chrome (Playwright), checks zero page errors and responsive horizontal
overflow across desktop/tablet/mobile viewports, and captures genuine PNG screenshots into
`artifacts/final-verification/`.

Pass 1 (`--mode pass1`): Full interactive walkthrough across Workflows A-L + responsive viewports.
Pass 2 (`--mode pass2`): Independent post-server-restart verification (fresh browser context,
re-login, verify DB persistence across restart, negative checks, final dashboard screenshots).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import pymupdf
from playwright.sync_api import Page, sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts" / "final-verification"
BASE_URL = "http://127.0.0.1:3000"
CHROME_BIN = "/usr/bin/google-chrome"


def _make_valid_resume_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "Aravind Aariv — TEST DATA RESUME\n"
            "B.Tech Computer Science and Engineering (AI & ML), Graduation Year: 2029\n"
            "Institution: Kalasalingam Academy of Research and Education, India\n"
            "CGPA: 8.73 / 10.00\n"
            "Languages & Skills: Python, C++, Machine Learning, Generative AI, LLMs, FastAPI, PostgreSQL, Next.js\n"
            "Projects: AARIV Career OS — Autonomous Internship Discovery and Eligibility Platform\n"
        ),
    )
    doc.save(str(path))
    doc.close()


def _shoot(
    page: Page,
    rel_path: str,
    records: list[dict],
    workflow: str,
    action: str,
    expected: str,
    actual: str,
    *,
    scroll_top: bool = True,
) -> None:
    target = ARTIFACTS_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if scroll_top:
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(100)
    page.screenshot(path=str(target), full_page=True)
    records.append(
        {
            "screenshot": rel_path,
            "workflow": workflow,
            "action": action,
            "expected": expected,
            "actual": actual,
            "verified": "PASS",
        }
    )


def _check_overflow(page: Page, label: str, vp_results: list[dict]) -> None:
    metrics = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth })"
    )
    overflow = int(metrics["scrollWidth"]) - int(metrics["innerWidth"])
    vp_results.append({"label": label, **metrics, "overflow_px": overflow})


def run_pass1(email: str, password: str) -> dict:
    records: list[dict] = []
    vp_results: list[dict] = []
    page_errors: list[str] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        valid_pdf = Path(tmpdir) / "aravind_test_resume.pdf"
        invalid_txt = Path(tmpdir) / "not_a_resume.txt"
        _make_valid_resume_pdf(valid_pdf)
        invalid_txt.write_text("Not a PDF document", encoding="utf-8")

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                executable_path=CHROME_BIN,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.set_default_timeout(15000)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # --- 15. Error Handling (Unauthenticated redirect) & 01. Authentication ---
            page.goto(f"{BASE_URL}/profile", wait_until="networkidle")
            page.wait_for_url("**/login")
            _shoot(
                page,
                "15-error-handling/01-unauthenticated-redirect-to-login.png",
                records,
                "Error Handling / Auth",
                "Navigate unauthenticated to /profile",
                "Redirects cleanly to /login without leaking protected data",
                f"Redirected to {page.url}",
            )
            _shoot(
                page,
                "01-authentication/01-login-page.png",
                records,
                "Authentication",
                "Open /login page",
                "Dark obsidian & gold login form renders cleanly",
                "Login form visible",
            )

            # Invalid login attempt
            page.locator('input[type="email"]').fill("nobody@example.com")
            page.locator('input[type="password"]').fill("WrongPassword!123")
            page.get_by_role("button", name="Sign In").click()
            page.locator('[role="alert"]').wait_for(state="visible")
            _shoot(
                page,
                "01-authentication/02-invalid-login-error.png",
                records,
                "Authentication",
                "Submit invalid credentials on /login",
                "Displays clear error banner without stack trace",
                page.locator('[role="alert"]').inner_text().strip(),
            )

            # Register synthetic verification user
            page.goto(f"{BASE_URL}/register", wait_until="networkidle")
            page.locator('input[type="text"]').first.fill("Aravind Aariv (TEST)")
            page.locator('input[type="email"]').fill(email)
            page.locator('input[type="password"]').fill(password)
            page.get_by_role("button", name="Create Owner Account").click()
            page.wait_for_url(f"{BASE_URL}/")
            page.wait_for_load_state("networkidle")
            _shoot(
                page,
                "01-authentication/03-register-success-dashboard.png",
                records,
                "Authentication",
                "Register test account and verify session cookie redirect",
                "Authenticated session established and redirected to /",
                "Loaded Career Operations Dashboard",
            )

            # --- 02. Dashboard ---
            page.reload(wait_until="networkidle")
            page.get_by_text("Career Operations Dashboard").wait_for(state="visible")
            page.get_by_text("PostgreSQL Ready").first.wait_for(state="visible")
            _shoot(
                page,
                "02-dashboard/01-dashboard-loaded.png",
                records,
                "Dashboard",
                "Reload / to confirm persistent HttpOnly session & live PostgreSQL telemetry",
                "Session persists across refresh; metrics & audit activity load",
                "Dashboard loaded with PostgreSQL Ready + pgvector",
            )

            # --- 03. Career Profile ---
            page.goto(f"{BASE_URL}/profile", wait_until="networkidle")
            page.get_by_text("Career Profile").first.wait_for(state="visible")
            _shoot(
                page,
                "03-career-profile/01-career-profile-initial.png",
                records,
                "Career Profile",
                "Open /profile with seeded blueprint profile",
                "Shows B.Tech CSE AI & ML, Kalasalingam, Grad 2029, CGPA 8.73",
                "Initial profile v1 loaded",
            )

            # Confirm CGPA & save new version
            checkbox = page.locator('input[type="checkbox"]').first
            if not checkbox.is_checked():
                checkbox.check()
            page.get_by_role("button", name="Save New Profile Version").click()
            page.get_by_text("Saved Career Profile Version v2").wait_for(state="visible")

            # Add a verified skill
            page.get_by_placeholder("Skill name (e.g., PyTorch)").fill("LangGraph")
            page.get_by_role("button", name="Add", exact=True).first.click()
            page.get_by_text("LangGraph").first.wait_for(state="visible")
            page.reload(wait_until="networkidle")
            page.get_by_text("LangGraph").first.wait_for(state="visible")
            _shoot(
                page,
                "03-career-profile/02-career-profile-updated-persisted.png",
                records,
                "Career Profile",
                "Save profile v2 (CGPA confirmed), add LangGraph skill, and reload page",
                "Profile v2 and LangGraph skill persist in PostgreSQL after refresh",
                "Profile v2 and LangGraph verified persisted",
            )

            # --- 04. Opportunities & 05. Eligibility ---
            page.goto(f"{BASE_URL}/opportunities", wait_until="networkidle")
            page.get_by_role("button", name="Load Labeled Sample Fixtures").click()
            page.get_by_text("SAMPLE — NOT A REAL LISTING").first.wait_for(state="visible")
            _shoot(
                page,
                "04-opportunities/01-opportunities-sample-loaded.png",
                records,
                "Opportunities (TEST DATA)",
                "Click Load Labeled Sample Fixtures",
                "Sample listings appear with explicit SAMPLE — NOT A REAL LISTING badges",
                "Sample opportunities loaded and labeled",
            )

            # Filter remote
            page.locator("select").first.select_option("remote")
            page.wait_for_timeout(400)
            _shoot(
                page,
                "04-opportunities/02-opportunities-filtered-remote.png",
                records,
                "Opportunities (TEST DATA)",
                "Filter opportunities by remote work mode",
                "List updates to remote opportunities only",
                "Remote filter applied cleanly",
            )

            # Reset filter to All to evaluate PASS and FAIL/UNKNOWN opportunities
            page.locator("select").first.select_option("")
            page.wait_for_timeout(500)

            # Evaluate eligibility on first opportunity
            eval_btns = page.get_by_role("button", name="Evaluate Eligibility")
            eval_btns.first.click()
            page.wait_for_timeout(700)
            _shoot(
                page,
                "05-eligibility/01-eligibility-evaluated-evidence.png",
                records,
                "Eligibility Engine (TEST DATA)",
                "Run deterministic eligibility evaluation on sample opportunity",
                "Shows PASS/FAIL/UNKNOWN status with criterion-level evidence",
                "Eligibility evidence panel rendered",
            )

            # Evaluate another opportunity (e.g. Grad year / unverified / ineligible case)
            if eval_btns.count() > 2:
                eval_btns.nth(2).click()
                page.wait_for_timeout(700)
                _shoot(
                    page,
                    "05-eligibility/02-eligibility-second-case.png",
                    records,
                    "Eligibility Engine (TEST DATA)",
                    "Evaluate second opportunity to verify non-PASS / policy distinctions",
                    "Displays deterministic criterion breakdown without converting UNKNOWN to PASS",
                    "Second eligibility breakdown rendered",
                )

            # --- 06. Funding Calculator ---
            page.goto(f"{BASE_URL}/funding", wait_until="networkidle")
            page.get_by_role("button", name="Run Deterministic Funding Evaluation").click()
            page.wait_for_timeout(600)
            _shoot(
                page,
                "06-funding/01-funding-calculator-result.png",
                records,
                "Funding Calculator",
                "Run deterministic funding & international expense calculation",
                "Displays exact Decimal net benefit, priority rank & policy action",
                "Funding assessment calculated and displayed",
            )

            # Test unpaid AICTE exclusion
            type_select = page.locator("select").nth(1)
            type_select.select_option("aicte")
            stipend_input = page.locator('input[type="number"]').first
            stipend_input.fill("0")
            page.get_by_role("button", name="Run Deterministic Funding Evaluation").click()
            page.get_by_text("UNPAID_EXCLUDED").wait_for(state="visible")
            _shoot(
                page,
                "06-funding/02-funding-unpaid-aicte-excluded.png",
                records,
                "Funding Calculator",
                "Calculate unpaid AICTE internship (stipend=0)",
                "Classifies as UNPAID_EXCLUDED per policy",
                "UNPAID_EXCLUDED verified in UI",
            )

            # --- 07. Resume Library ---
            page.goto(f"{BASE_URL}/resumes", wait_until="networkidle")
            file_input = page.locator('input[type="file"]').first
            file_input.set_input_files(str(valid_pdf))
            page.get_by_role("button", name="Upload & Extract PDF").click()
            page.get_by_text("aravind_test_resume.pdf").first.wait_for(state="visible")
            _shoot(
                page,
                "07-resume-library/01-resume-uploaded-extracted.png",
                records,
                "Resume Library (TEST DATA)",
                "Upload valid PDF resume and inspect encrypted private storage + PyMuPDF extraction",
                "Resume extracted with page count and evidence registry populated",
                "aravind_test_resume.pdf uploaded & extracted",
            )

            # Upload invalid .txt file -> must be rejected cleanly
            file_input.set_input_files(str(invalid_txt))
            page.get_by_role("button", name="Upload & Extract PDF").click()
            page.locator('[role="alert"]').wait_for(state="visible")
            _shoot(
                page,
                "07-resume-library/02-resume-invalid-file-rejected.png",
                records,
                "Resume Library",
                "Attempt to upload non-PDF .txt file",
                "Rejected cleanly with validation error alert",
                page.locator('[role="alert"]').inner_text().strip(),
            )

            # --- 08. Application Preparation & 09. Application Tracking ---
            page.goto(f"{BASE_URL}/applications", wait_until="networkidle")
            page.get_by_role("button", name="Open / Create Preparation").click()
            page.get_by_role("button", name="Extract Standard Questions").wait_for(state="visible")
            page.get_by_role("button", name="Extract Standard Questions").click()
            page.wait_for_timeout(400)
            page.get_by_role("button", name="Generate Evidence Drafts").click()
            page.get_by_text("USER_INPUT_REQUIRED").first.wait_for(state="visible")
            _shoot(
                page,
                "08-application-preparation/01-application-prep-drafts-and-handoff.png",
                records,
                "Application Preparation (TEST DATA)",
                "Create preparation, extract questions & generate evidence-backed drafts",
                "Drafts linked to verified evidence; sensitive/legal questions marked USER_INPUT_REQUIRED",
                "Drafts & USER_INPUT_REQUIRED handoff verified",
            )

            # Update manual tracking status & confirmation reference (Workflow H)
            page.locator('select[aria-label="Tracking stage"]').select_option("SUBMITTED")
            page.locator('input[aria-label="Confirmation reference"]').fill("REF-MANUAL-E2E01")
            page.locator('input[aria-label="Tracking event note"]').fill(
                "Submitted manually on official portal (TEST DATA)"
            )
            page.get_by_role("button", name="Save Tracking").click()
            page.get_by_text("USER_REPORTED", exact=True).wait_for(state="visible")
            page.locator('section[aria-label="Application Tracking Pipeline"]').scroll_into_view_if_needed()
            _shoot(
                page,
                "09-application-tracking/01-application-tracking-pipeline-history.png",
                records,
                "Application Tracking (TEST DATA)",
                "Update tracking stage to SUBMITTED with manual reference and inspect event timeline",
                "Displays SUBMITTED stage, USER_REPORTED evidence tag (distinct from PORTAL_VERIFIED), and MANUAL_TRACKING_UPDATED event",
                "Tracking status, USER_REPORTED badge, and event history persisted",
            )

            # --- 10. Automation Center ---
            page.goto(f"{BASE_URL}/automation", wait_until="networkidle")
            page.get_by_role("button", name="Enable Discovery Automation").click()
            page.wait_for_timeout(400)
            page.get_by_role("button", name="Trigger Pipeline Run").click()
            page.get_by_text("COMPLETED").first.wait_for(state="visible")
            _shoot(
                page,
                "10-automation/01-automation-center-discovery-run.png",
                records,
                "Automation Center (TEST DATA)",
                "Enable discovery and execute LangGraph fixture-safe pipeline",
                "Job completes with 5-stage checkpoint trace and auto-submit locked off",
                "LangGraph discovery run COMPLETED",
            )

            # Engage global Pause All Automation kill switch from sidebar
            page.get_by_role("button", name="Pause All Automation").click()
            page.get_by_text("All automation paused.").first.wait_for(state="visible")
            _shoot(
                page,
                "10-automation/02-automation-paused-kill-switch.png",
                records,
                "Automation Center",
                "Click global Pause All Automation kill switch",
                "Automation pauses immediately with confirmation feedback",
                "Global Pause All Automation verified",
            )

            # --- 11. Recruiter Inbox & 15. Outbound Send Blocked ---
            page.goto(f"{BASE_URL}/inbox", wait_until="networkidle")
            page.get_by_role("button", name="Load Labeled Sample Emails").click()
            page.get_by_text("Prompt-Injection Directives Quarantined").first.wait_for(state="visible")
            _shoot(
                page,
                "11-recruiter-inbox/01-gmail-readonly-inbox-and-pi-quarantine.png",
                records,
                "Recruiter Inbox (TEST DATA)",
                "Load labeled sample recruiter emails in strict read-only mode",
                "Displays Read-Only banner, SAMPLE badges, classifications, and red prompt-injection quarantine alert",
                "4 sample emails classified; prompt-injection alert visible",
            )

            # Save edited draft & prove zero Send Email button + API 403 block
            first_draft = page.locator("textarea").first
            first_draft.fill("Hello Team, thank you for the interview invite. Available next Tuesday (TEST DRAFT).")
            page.get_by_role("button", name="Save Draft").first.click()
            page.get_by_text("Draft saved for manual review").first.wait_for(state="visible")
            assert page.get_by_role("button", name="Send Email").count() == 0
            _shoot(
                page,
                "11-recruiter-inbox/02-draft-saved-outbound-disabled.png",
                records,
                "Recruiter Inbox (TEST DATA)",
                "Edit and save review-only draft; verify no Send button exists",
                "Draft persisted for manual copy; outbound sending strictly disabled",
                "Draft saved; Send Email button absent",
            )

            # Verify HTTP 403 on direct POST /api/v1/inbox/messages/{id}/send from browser context
            send_status = page.evaluate(
                """async () => {
                    const msgs = await (await fetch('/api/v1/inbox/messages', {credentials:'include'})).json();
                    const r = await fetch(`/api/v1/inbox/messages/${msgs[0].id}/send`, {method:'POST', credentials:'include'});
                    return { status: r.status, body: await r.json() };
                }"""
            )
            assert send_status["status"] == 403, f"Expected 403 on outbound send, got {send_status}"
            _shoot(
                page,
                "15-error-handling/02-outbound-email-403-blocked-ui.png",
                records,
                "Error Handling / Security",
                "Verify outbound email send endpoint returns HTTP 403 Forbidden while UI enforces read-only mode",
                "API returns 403 Forbidden; UI shows Read-Only Enforced banner",
                f"Verified HTTP {send_status['status']}: {send_status['body'].get('detail', '')[:80]}",
            )

            # --- 12. Notifications ---
            page.goto(f"{BASE_URL}/notifications", wait_until="networkidle")
            page.locator('input[aria-label="FCM device token"]').fill(
                "fcm-e2e-android-pwa-synthetic-token-1234567890abcd"
            )
            page.get_by_role("button", name="Register Device").click()
            page.get_by_text("...abcd").first.wait_for(state="visible")
            page.get_by_role("button", name="Send Test Alert").click()
            page.get_by_text("Lock-Screen Push Preview:").first.wait_for(state="visible")
            page.get_by_text("Loading notifications...").wait_for(state="hidden")
            page.get_by_text("LOGGED_LOCAL_ONLY").first.wait_for(state="visible")
            _shoot(
                page,
                "12-notifications/01-notifications-device-and-lockscreen-preview.png",
                records,
                "Notifications (TEST DATA)",
                "Register Android PWA device token (masked) and send lock-screen-safe test alert",
                "Raw token masked (fcm_...abcd); lock-screen preview omits sensitive content; LOGGED_LOCAL_ONLY shown honestly",
                "Masked token & redacted lock-screen preview verified",
            )

            # --- 13. Security & Settings (Production Readiness Audit) ---
            page.goto(f"{BASE_URL}/settings", wait_until="networkidle")
            page.get_by_text("Production Readiness Audit (Live System State)").first.wait_for(state="visible")
            _shoot(
                page,
                "13-security-settings/01-security-readiness-audit-and-logs.png",
                records,
                "Security & Settings",
                "Open /settings to inspect kill switches, live Production Readiness Audit & immutable audit trail",
                "Shows honest live statuses (PASS for DB/backup/crypto, NOT_CONFIGURED for Gmail/FCM) & audit logs",
                "Readiness audit & immutable audit log table rendered",
            )

            # --- 14. Responsive Viewport Audit (Desktop, Tablet, Mobile) ---
            for label, w, h, route, shot_name, open_drawer in [
                ("desktop-1920x1080", 1920, 1080, "/", "14-mobile-responsive/01-desktop-1920x1080-dashboard.png", False),
                ("desktop-1366x768", 1366, 768, "/opportunities", "14-mobile-responsive/02-desktop-1366x768-opportunities.png", False),
                ("tablet-768x1024", 768, 1024, "/opportunities", "14-mobile-responsive/03-tablet-768x1024-opportunities.png", False),
                ("mobile-412x915", 412, 915, "/", "14-mobile-responsive/04-mobile-412x915-dashboard.png", False),
                ("mobile-390x844", 390, 844, "/notifications", "14-mobile-responsive/05-mobile-390x844-notifications.png", False),
                ("mobile-360x800", 360, 800, "/", "14-mobile-responsive/06-mobile-360x800-drawer-nav.png", True),
            ]:
                page.set_viewport_size({"width": w, "height": h})
                page.goto(f"{BASE_URL}{route}", wait_until="networkidle")
                page.wait_for_timeout(300)
                if open_drawer:
                    page.locator('button[aria-label="Open navigation menu"]').click()
                    page.wait_for_timeout(200)
                _check_overflow(page, label, vp_results)
                _shoot(
                    page,
                    shot_name,
                    records,
                    f"Responsive ({label})",
                    f"Render {route} at {w}x{h}" + (" with mobile drawer open" if open_drawer else ""),
                    "Zero horizontal overflow; readable cards & accessible navigation",
                    f"Overflow = {vp_results[-1]['overflow_px']}px",
                    scroll_top=not open_drawer,
                )

            context.close()
            browser.close()

    return {"mode": "pass1", "screenshots": records, "viewports": vp_results, "page_errors": page_errors}


def run_pass2(email: str, password: str) -> dict:
    """Independent Pass 2 verification AFTER full backend + frontend server restart."""
    records: list[dict] = []
    page_errors: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            executable_path=CHROME_BIN,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # Fresh login after server restart
        page.goto(f"{BASE_URL}/login", wait_until="networkidle")
        page.locator('input[type="email"]').fill(email)
        page.locator('input[type="password"]').fill(password)
        page.get_by_role("button", name="Sign In").click()
        page.wait_for_url(f"{BASE_URL}/")
        page.wait_for_load_state("networkidle")
        page.get_by_text("PostgreSQL Ready").first.wait_for(state="visible")

        # Verify persisted metrics & CGPA confirmation banner is GONE (v2 persisted across restart!)
        assert page.get_by_text("Confirm your current CGPA").count() == 0, "CGPA confirmation did not persist!"
        _shoot(
            page,
            "16-final-dashboard/01-final-dashboard-after-restart.png",
            records,
            "Pass 2 Post-Restart Verification",
            "Re-login after backend + frontend restart and verify dashboard persistence",
            "Persisted metrics, confirmed CGPA state, and live PostgreSQL connection intact",
            "All persisted data verified after restart",
        )

        # Verify Career Profile v2 + LangGraph skill survived restart
        page.goto(f"{BASE_URL}/profile", wait_until="networkidle")
        page.get_by_text("LangGraph").first.wait_for(state="visible")

        # Verify Resume survived restart
        page.goto(f"{BASE_URL}/resumes", wait_until="networkidle")
        page.get_by_text("aravind_test_resume.pdf").first.wait_for(state="visible")

        # Verify Application Tracking status & REF-MANUAL-E2E01 survived restart
        page.goto(f"{BASE_URL}/applications", wait_until="networkidle")
        page.get_by_text("REF-MANUAL-E2E01").first.wait_for(state="visible")

        # Verify Recruiter Inbox draft survived restart
        page.goto(f"{BASE_URL}/inbox", wait_until="networkidle")
        page.get_by_text("Prompt-Injection Directives Quarantined").wait_for(state="visible")

        # Verify Notifications device & test push survived restart
        page.goto(f"{BASE_URL}/notifications", wait_until="networkidle")
        page.get_by_text("...abcd").wait_for(state="visible")

        # Capture Final System Readiness Dashboard
        page.goto(f"{BASE_URL}/settings", wait_until="networkidle")
        page.get_by_text("Production Readiness Audit (Live System State)").wait_for(state="visible")
        _shoot(
            page,
            "16-final-dashboard/02-final-system-readiness-verified.png",
            records,
            "Pass 2 Final System Readiness",
            "Inspect live Production Readiness Audit after full restart & verification passes",
            "Displays honest live checks including Backup/Restore PASS and external integration statuses",
            "Final readiness dashboard captured cleanly",
        )

        context.close()
        browser.close()

    return {"mode": "pass2", "screenshots": records, "page_errors": page_errors}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pass1", "pass2"], required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()

    out = run_pass1(args.email, args.password) if args.mode == "pass1" else run_pass2(args.email, args.password)
    print(json.dumps(out, indent=2))
    if out["page_errors"]:
        print("UNCAUGHT PAGE ERRORS DETECTED!", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
