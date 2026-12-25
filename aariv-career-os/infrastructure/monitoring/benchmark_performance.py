"""Phase 9 — Real Performance & Reliability Benchmark against FastAPI + PostgreSQL.

Measures actual response latencies (ms), isolated PyMuPDF extraction latency,
concurrent read throughput, and process RSS memory (MB) cleanly, then cleans up
all temporary benchmark records from PostgreSQL.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import resource
import statistics
import sys
import time
from pathlib import Path

import pymupdf

os.environ["APP_ENV"] = "testing"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine
from app.main import create_app


def _make_sample_pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            (
                f"Aravind Aariv — Page {i + 1}\n"
                "B.Tech CSE (AI & ML), Kalasalingam Academy of Research and Education (2029)\n"
                "Skills: Python, C++, PyTorch, FastAPI, PostgreSQL, LangGraph, Next.js\n"
                "Projects: AARIV Career OS autonomous internship platform.\n"
            ),
        )
    data = doc.tobytes()
    doc.close()
    return data


def _measure(fn, iterations: int = 5) -> dict[str, float]:
    times_ms: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        fn()
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    return {
        "iterations": iterations,
        "min_ms": round(min(times_ms), 2),
        "median_ms": round(statistics.median(times_ms), 2),
        "max_ms": round(max(times_ms), 2),
    }


def main() -> None:
    app = create_app()
    results: dict[str, object] = {}
    bench_email = f"bench.p9.{int(time.time())}@example.com"

    try:
        with TestClient(app) as client:
            # 1. Auth register & login
            t0 = time.perf_counter()
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": bench_email, "password": "BenchPassword!2029", "full_name": "Bench User"},
            )
            assert reg.status_code == 201, reg.text
            results["auth_register_argon2id_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

            results["auth_login_argon2id"] = _measure(
                lambda: client.post(
                    "/api/v1/auth/login",
                    json={"email": bench_email, "password": "BenchPassword!2029"},
                ),
                iterations=3,
            )

            # 2. Health & Dashboard & Readiness
            results["health_live"] = _measure(lambda: client.get("/api/v1/health/live"), 10)
            results["health_ready_db"] = _measure(lambda: client.get("/api/v1/health/ready"), 10)
            results["dashboard_summary"] = _measure(lambda: client.get("/api/v1/dashboard/summary"), 10)
            results["readiness_audit"] = _measure(lambda: client.get("/api/v1/system/readiness-audit"), 5)

            # 3. Seed & filter opportunities + eligibility + funding
            seed_opps = client.post("/api/v1/opportunities/seed-samples")
            assert seed_opps.status_code == 200
            opp_id = seed_opps.json()["items"][0]["id"]

            results["opportunities_filter"] = _measure(
                lambda: client.get("/api/v1/opportunities?work_mode=remote&sort_by=deadline"), 10
            )
            results["eligibility_evaluate"] = _measure(
                lambda: client.post(f"/api/v1/opportunities/{opp_id}/evaluate-eligibility"), 5
            )
            results["funding_calculate"] = _measure(
                lambda: client.post(
                    "/api/v1/funding/calculate",
                    json={
                        "currency": "USD",
                        "work_mode": "onsite",
                        "country": "Germany",
                        "internship_type": "research",
                        "stipend_is_confirmed": True,
                        "confirmed_stipend": "3000",
                        "confirmed_travel_support": "1200",
                        "confirmed_accommodation_support": "1500",
                        "other_confirmed_support": "300",
                        "flight_cost": "1000",
                        "visa_cost": "200",
                        "insurance_cost": "150",
                        "accommodation_cost": "1400",
                        "food_cost": "600",
                        "local_transport_cost": "150",
                        "other_mandatory_cost": "100",
                        "travel_coverage_confirmed": True,
                        "accommodation_coverage_confirmed": True,
                        "location_matches_preference": True,
                    },
                ),
                10,
            )

            # 4. Resume upload + isolated subprocess PyMuPDF extraction (2-page & 10-page PDF)
            pdf_2p = _make_sample_pdf(2)
            t0 = time.perf_counter()
            up2 = client.post(
                "/api/v1/resumes",
                files={"file": ("bench_2p.pdf", pdf_2p, "application/pdf")},
                data={"label": "Bench 2p"},
            )
            assert up2.status_code == 201, up2.text
            results["resume_upload_and_isolated_pdf_extract_2p_ms"] = round(
                (time.perf_counter() - t0) * 1000.0, 2
            )
            resume_id = up2.json()["resume"]["id"]

            pdf_10p = _make_sample_pdf(10)
            t0 = time.perf_counter()
            up10 = client.post(
                "/api/v1/resumes",
                files={"file": ("bench_10p.pdf", pdf_10p, "application/pdf")},
                data={"label": "Bench 10p"},
            )
            assert up10.status_code == 201, up10.text
            results["resume_upload_and_isolated_pdf_extract_10p_ms"] = round(
                (time.perf_counter() - t0) * 1000.0, 2
            )

            # 5. Application preparation + question extraction + drafting
            t0 = time.perf_counter()
            prep = client.post(
                "/api/v1/preparations",
                json={"opportunity_id": opp_id, "resume_id": resume_id},
            )
            assert prep.status_code == 201, prep.text
            app_id = prep.json()["id"]
            client.post(
                f"/api/v1/preparations/{app_id}/questions",
                json={"include_standard_opportunity_questions": True},
            )
            client.post(f"/api/v1/preparations/{app_id}/draft")
            results["application_prep_extract_and_draft_ms"] = round(
                (time.perf_counter() - t0) * 1000.0, 2
            )

            # 6. Gmail sample inbox + notifications
            t0 = time.perf_counter()
            client.post("/api/v1/inbox/seed-samples")
            results["gmail_inbox_seed_classify_and_notify_ms"] = round(
                (time.perf_counter() - t0) * 1000.0, 2
            )
            results["notifications_list"] = _measure(lambda: client.get("/api/v1/notifications"), 10)

            # 7. Account JSON export
            results["account_export"] = _measure(lambda: client.get("/api/v1/account/export"), 5)

            # 8. Concurrent reads (8 threads x 5 requests = 40 requests)
            cookies = dict(client.cookies)

            def _worker() -> list[int]:
                statuses = []
                with TestClient(app) as c:
                    for k, v in cookies.items():
                        c.cookies.set(k, v)
                    for _ in range(5):
                        statuses.append(c.get("/api/v1/dashboard/summary").status_code)
                return statuses

            t0 = time.perf_counter()
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                all_statuses = [
                    code for batch in pool.map(lambda _: _worker(), range(8)) for code in batch
                ]
            elapsed_conc_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            results["concurrent_40_dashboard_reads"] = {
                "total_requests": len(all_statuses),
                "all_200": all(s == 200 for s in all_statuses),
                "total_wall_ms": elapsed_conc_ms,
                "throughput_req_per_sec": round(len(all_statuses) / (elapsed_conc_ms / 1000.0), 1),
            }

            # Peak RSS memory (Linux ru_maxrss is in KB)
            peak_rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)
            results["peak_process_rss_mb"] = peak_rss_mb

            # 9. Account deletion latency
            t0 = time.perf_counter()
            del_resp = client.request(
                "DELETE",
                "/api/v1/account",
                json={"confirm_phrase": "DELETE MY AARIV CAREER OS DATA"},
            )
            assert del_resp.status_code == 200, del_resp.text
            results["account_delete_cascade_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM opportunities WHERE is_sample = true"))
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": bench_email})

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
