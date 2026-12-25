"""Phase 3 tests: deterministic Eligibility Engine (PASS / FAIL / UNKNOWN & boundary cases)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.models.opportunity import Opportunity, OpportunityRequirement
from app.models.profile import CareerProfile, Skill
from app.services.eligibility_engine import evaluate_opportunity_eligibility_pure


def _make_profile(**overrides) -> CareerProfile:
    defaults = {
        "degree": "B.Tech",
        "discipline": "Computer Science and Engineering",
        "specialization": "Artificial Intelligence and Machine Learning",
        "institution": "Kalasalingam Academy of Research and Education",
        "country": "India",
        "graduation_year": 2029,
        "cgpa": Decimal("8.73"),
        "cgpa_scale": Decimal("10.00"),
        "cgpa_last_confirmed_at": datetime.now(UTC),
        "current_academic_year": "2nd Year",
        "semester": "Semester 4",
        "availability_window": "May 2027 - July 2027",
        "preferred_internship_duration": "8-12 weeks",
        "work_authorization": "Indian Citizen",
        "nationality": "India",
        "preferred_roles": ["Software Development Engineering", "AI/ML Engineering"],
        "preferred_locations": ["Remote (Global)", "Bengaluru"],
        "remote_preference": "remote_first",
        "primary_language": "Python",
        "dsa_language": "C++",
        "technical_interests": ["Machine Learning", "Generative AI", "LLMs", "AI Agents"],
    }
    defaults.update(overrides)
    return CareerProfile(**defaults)


def _make_opp(requirements=None, **overrides) -> Opportunity:
    defaults = {
        "employer_name": "Anthropic",
        "title": "AI & LLM Engineering Intern",
        "description": "Work on Python LLM agents and backend software engineering.",
        "official_url": "https://www.anthropic.com/careers",
        "application_url": "https://boards.greenhouse.io/anthropic/jobs/1",
        "application_url_verified": True,
        "location": "Remote (Global)",
        "country": "USA",
        "work_mode": "remote",
        "internship_type": "private",
        "stipend_amount": Decimal("3000.00"),
        "stipend_currency": "USD",
        "deadline": datetime.now(UTC) + timedelta(days=20),
        "authenticity_status": "VERIFIED",
        "authenticity_notes": "Verified ATS domain.",
        "dedupe_fingerprint": "fp-test-1",
    }
    defaults.update(overrides)
    opp = Opportunity(**defaults)
    opp.requirements = requirements or []
    return opp


def test_eligible_paid_remote_internship_passes() -> None:
    profile = _make_profile()
    skills = [Skill(skill_name="Python"), Skill(skill_name="C++")]
    reqs = [
        OpportunityRequirement(
            requirement_type="degree", requirement_text="B.Tech CS/AI", required_value="B.Tech"
        ),
        OpportunityRequirement(
            requirement_type="graduation_year",
            requirement_text="Class of 2028-2029",
            required_value="2028-2029",
        ),
        OpportunityRequirement(
            requirement_type="cgpa", requirement_text="Min CGPA 8.73", required_value="8.73"
        ),
        OpportunityRequirement(
            requirement_type="skills",
            requirement_text="Python and Machine Learning",
            required_value="Python,Machine Learning",
        ),
        OpportunityRequirement(
            requirement_type="experience",
            requirement_text="0 years / student",
            required_value="0 years",
        ),
    ]
    opp = _make_opp(requirements=reqs)
    overall, score, _, missing, blocking = evaluate_opportunity_eligibility_pure(
        opportunity=opp, profile=profile, skills=skills
    )
    assert overall == "PASS"
    assert score == Decimal("100.00")
    assert missing == []
    assert blocking == []


def test_wrong_graduation_year_fails() -> None:
    profile = _make_profile(graduation_year=2029)
    opp = _make_opp(
        requirements=[
            OpportunityRequirement(
                requirement_type="graduation_year",
                requirement_text="Graduating in 2026 or 2027 only",
                required_value="2026,2027",
            )
        ]
    )
    overall, _, criteria, _, blocking = evaluate_opportunity_eligibility_pure(
        opportunity=opp, profile=profile, skills=[]
    )
    assert overall == "FAIL"
    grad = next(c for c in criteria if c.criterion == "graduation_year")
    assert grad.status == "FAIL"
    assert any("graduation_year" in b for b in blocking)


def test_missing_cgpa_returns_unknown_never_pass() -> None:
    profile = _make_profile(cgpa=None)
    opp = _make_opp(
        requirements=[
            OpportunityRequirement(
                requirement_type="cgpa", requirement_text="Minimum CGPA 8.0", required_value="8.0"
            )
        ]
    )
    overall, _, criteria, missing, blocking = evaluate_opportunity_eligibility_pure(
        opportunity=opp, profile=profile, skills=[]
    )
    assert overall == "UNKNOWN"
    cgpa_crit = next(c for c in criteria if c.criterion == "cgpa")
    assert cgpa_crit.status == "UNKNOWN"
    assert any("cgpa" in m for m in missing)
    assert any("cgpa" in b for b in blocking)


def test_unconfirmed_cgpa_blocks_when_strict_confirmation_required() -> None:
    profile = _make_profile(cgpa=Decimal("8.73"), cgpa_last_confirmed_at=None)
    opp = _make_opp(
        requirements=[
            OpportunityRequirement(
                requirement_type="cgpa", requirement_text="Min 8.0", required_value="8.0"
            )
        ]
    )
    overall, _, _, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=opp, profile=profile, skills=[], require_confirmed_cgpa=True
    )
    assert overall == "UNKNOWN"


def test_cgpa_below_cutoff_and_4_point_scale_conversion() -> None:
    profile = _make_profile(cgpa=Decimal("8.73"), cgpa_scale=Decimal("10.00"))
    # 9.0 cutoff -> FAIL
    opp_high = _make_opp(
        requirements=[
            OpportunityRequirement(
                requirement_type="cgpa", requirement_text="Min 9.0", required_value="9.0"
            )
        ]
    )
    overall_high, _, _, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=opp_high, profile=profile, skills=[]
    )
    assert overall_high == "FAIL"

    # 3.2/4.0 (= 8.0/10.0) -> PASS
    opp_us = _make_opp(
        requirements=[
            OpportunityRequirement(
                requirement_type="cgpa", requirement_text="Min 3.2/4.0", required_value="3.2"
            )
        ]
    )
    overall_us, _, _, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=opp_us, profile=profile, skills=[]
    )
    assert overall_us == "PASS"


def test_unverified_employer_and_non_technical_keyword_stuffing() -> None:
    profile = _make_profile()

    unverified = _make_opp(authenticity_status="UNVERIFIED", application_url_verified=False)
    ov_unv, _, _, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=unverified, profile=profile, skills=[]
    )
    assert ov_unv == "UNKNOWN"

    sales_noise = _make_opp(
        title="AI Sales Intern",
        description="Cold calling leads for our AI platform.",
    )
    ov_sales, _, criteria, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=sales_noise, profile=profile, skills=[]
    )
    assert ov_sales == "FAIL"
    assert next(c for c in criteria if c.criterion == "role_relevance").status == "FAIL"


def test_experience_nationality_deadline_and_location_checks() -> None:
    profile = _make_profile(remote_preference="remote_only", preferred_locations=["Remote"])

    # Past deadline + 2+ years experience + India onsite conflicts with remote_only
    opp = _make_opp(
        location="Mumbai, India",
        country="India",
        work_mode="onsite",
        deadline=datetime.now(UTC) - timedelta(days=1),
        requirements=[
            OpportunityRequirement(
                requirement_type="experience",
                requirement_text="2+ years industry experience",
                required_value="2+ years",
            ),
            OpportunityRequirement(
                requirement_type="work_authorization",
                requirement_text="US Citizen Only",
                required_value="US Citizen Only",
            ),
        ],
    )
    overall, _, criteria, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=opp, profile=profile, skills=[]
    )
    assert overall == "FAIL"
    statuses = {c.criterion: c.status for c in criteria}
    assert statuses["deadline"] == "FAIL"
    assert statuses["experience"] == "FAIL"
    assert statuses["work_authorization"] == "FAIL"
    assert statuses["location_and_work_mode"] == "FAIL"


def test_eligibility_api_and_history_persistence(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "elig-api@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert res.status_code == 201

    seeded = client.post("/api/v1/opportunities/seed-samples").json()["items"]
    hf = next(i for i in seeded if "HuggingFace" in i["employer_name"])

    ev1 = client.post(
        f"/api/v1/opportunities/{hf['id']}/evaluate-eligibility",
        json={"require_confirmed_cgpa": False},
    )
    assert ev1.status_code == 200
    assert ev1.json()["overall_status"] == "PASS"

    # Strict confirmed CGPA check returns UNKNOWN because user hasn't confirmed CGPA yet
    ev2 = client.post(
        f"/api/v1/opportunities/{hf['id']}/evaluate-eligibility",
        json={"require_confirmed_cgpa": True},
    )
    assert ev2.status_code == 200
    assert ev2.json()["overall_status"] == "UNKNOWN"

    history = client.get(f"/api/v1/opportunities/{hf['id']}/eligibility-history")
    assert history.status_code == 200
    assert len(history.json()) == 2
