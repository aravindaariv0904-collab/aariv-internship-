"""Phase 2 tests: source registry, authenticity verification, deduplication, search, and samples."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def _auth(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "phase2@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert res.status_code == 201


def test_source_registry_crud_and_https_validation(client: TestClient) -> None:
    _auth(client)

    # HTTP source rejected
    bad = client.post(
        "/api/v1/sources",
        json={
            "name": "Insecure Portal",
            "source_type": "company_portal",
            "base_url": "http://example.com/jobs",
        },
    )
    assert bad.status_code == 400

    # Valid HTTPS official source created
    created = client.post(
        "/api/v1/sources",
        json={
            "name": "HuggingFace Careers",
            "source_type": "company_portal",
            "base_url": "https://huggingface.co/jobs",
            "trust_tier": "official",
            "automation_permitted": False,
        },
    )
    assert created.status_code == 201
    source_id = created.json()["id"]

    listed = client.get("/api/v1/sources").json()
    assert len(listed) == 1
    assert listed[0]["name"] == "HuggingFace Careers"

    assert client.delete(f"/api/v1/sources/{source_id}").status_code == 200
    assert client.get("/api/v1/sources").json() == []


def test_authenticity_classification_and_deduplication_preserves_sources(client: TestClient) -> None:
    _auth(client)

    # 1. Verified ATS linked to official employer domain
    res1 = client.post(
        "/api/v1/opportunities",
        json={
            "employer_name": "Anthropic",
            "title": "Software Engineering Intern",
            "description": "Build distributed Python and AI safety infrastructure.",
            "official_url": "https://www.anthropic.com/careers",
            "application_url": "https://boards.greenhouse.io/anthropic/jobs/12345",
            "location": "Remote",
            "country": "USA",
            "work_mode": "remote",
            "stipend_amount": "4000.00",
            "stipend_currency": "USD",
            "deadline": (datetime.now(UTC) + timedelta(days=14)).isoformat(),
        },
    )
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["duplicate_merged"] is False
    assert body1["opportunity"]["authenticity_status"] == "VERIFIED"
    assert body1["opportunity"]["application_url_verified"] is True
    opp_id = body1["opportunity"]["id"]

    # 2. Duplicate submission from alternate URL merges instead of creating duplicate row,
    #    and preserves alternate source URL in raw_metadata.alternate_sources
    res_dup = client.post(
        "/api/v1/opportunities",
        json={
            "employer_name": "anthropic",
            "title": "Software Engineering Intern",
            "description": (
                "Build distributed Python and AI safety infrastructure with full team mentorship "
                "and LLM evaluation tooling."
            ),
            "official_url": "https://anthropic.com/jobs",
            "application_url": "https://boards.greenhouse.io/anthropic/jobs/12345?utm_source=mirror",
            "location": "Remote",
            "country": "USA",
            "work_mode": "remote",
            "stipend_amount": "4200.00",
            "stipend_currency": "USD",
        },
    )
    assert res_dup.status_code == 201
    body_dup = res_dup.json()
    assert body_dup["duplicate_merged"] is True
    assert body_dup["opportunity"]["id"] == opp_id
    assert body_dup["opportunity"]["stipend_amount"] == "4200.00"
    alt_sources = body_dup["opportunity"]["raw_metadata"]["alternate_sources"]
    assert len(alt_sources) >= 1
    assert "utm_source=mirror" in alt_sources[0]["application_url"]

    # 3. Fee-requesting scam is deterministically REJECTED
    scam = client.post(
        "/api/v1/opportunities",
        json={
            "employer_name": "FakeTech",
            "title": "AI Intern",
            "description": "Pay a non-refundable registration fee to join our AI internship.",
            "official_url": "https://faketech.example/careers",
            "application_url": "https://faketech.example/apply",
            "work_mode": "remote",
        },
    )
    assert scam.status_code == 201
    assert scam.json()["opportunity"]["authenticity_status"] == "REJECTED"
    assert scam.json()["opportunity"]["application_url_verified"] is False

    # 4. Unverified Google Form stays UNVERIFIED
    gform = client.post(
        "/api/v1/opportunities",
        json={
            "employer_name": "Stealth Startup",
            "title": "ML Intern",
            "description": "Apply for ML internship via Google Form.",
            "official_url": "https://stealthstartup.example",
            "application_url": "https://forms.gle/abc123",
            "work_mode": "remote",
        },
    )
    assert gform.status_code == 201
    assert gform.json()["opportunity"]["authenticity_status"] == "UNVERIFIED"


def test_sample_seed_filtering_and_sorting(client: TestClient) -> None:
    _auth(client)

    seeded = client.post("/api/v1/opportunities/seed-samples")
    assert seeded.status_code == 200
    items = seeded.json()["items"]
    assert len(items) == 5
    # Every sample must be explicitly flagged is_sample=True
    assert all(item["is_sample"] is True for item in items)

    # Excluding samples returns 0 real records
    real_only = client.get("/api/v1/opportunities?include_samples=false").json()
    assert real_only["total"] == 0

    # Government filter returns the AICTE sample
    gov = client.get("/api/v1/opportunities?government_only=true").json()
    assert gov["total"] == 1
    assert "AICTE" in gov["items"][0]["employer_name"]

    # Deadline sorting orders soonest deadline first
    by_deadline = client.get("/api/v1/opportunities?sort_by=deadline").json()["items"]
    deadlines = [i["deadline"] for i in by_deadline if i["deadline"]]
    assert deadlines == sorted(deadlines)

    # Authenticity filter returns only VERIFIED items
    verified = client.get("/api/v1/opportunities?authenticity_status=VERIFIED").json()["items"]
    assert len(verified) >= 2
    assert all(v["authenticity_status"] == "VERIFIED" for v in verified)
