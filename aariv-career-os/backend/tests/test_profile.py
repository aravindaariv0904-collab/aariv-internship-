"""Career profile seeding, versioned updates, persistence, and skills/projects/certifications tests."""

from fastapi.testclient import TestClient


def _register_and_auth(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "profile@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert res.status_code == 201


def test_initial_profile_matches_blueprint_and_updates_create_versions(client: TestClient) -> None:
    _register_and_auth(client)

    res = client.get("/api/v1/profile")
    assert res.status_code == 200
    bundle = res.json()
    profile = bundle["profile"]

    # Verify blueprint initial facts
    assert profile["degree"] == "B.Tech"
    assert profile["discipline"] == "Computer Science and Engineering"
    assert profile["specialization"] == "Artificial Intelligence and Machine Learning"
    assert profile["institution"] == "Kalasalingam Academy of Research and Education"
    assert profile["country"] == "India"
    assert profile["graduation_year"] == 2029
    assert profile["cgpa"] == "8.73"
    assert profile["cgpa_last_confirmed_at"] is None  # Must not assume confirmed until user confirms
    assert profile["portfolio_url"] == "https://aravind-aariv.netlify.app/"
    assert profile["github_url"] == "https://github.com/aravindaariv0904-collab"
    assert bundle["total_versions"] == 1

    # Update profile and explicitly confirm CGPA
    update_payload = {
        "degree": "B.Tech",
        "discipline": "Computer Science and Engineering",
        "specialization": "Artificial Intelligence and Machine Learning",
        "institution": "Kalasalingam Academy of Research and Education",
        "country": "India",
        "graduation_year": 2029,
        "cgpa": "8.85",
        "cgpa_scale": "10.00",
        "confirm_cgpa_current": True,
        "current_academic_year": "2nd Year",
        "semester": "Semester 4",
        "availability_window": "May 2027 - July 2027",
        "preferred_internship_duration": "8-12 weeks",
        "work_authorization": "Indian Citizen",
        "nationality": "India",
        "preferred_roles": ["AI/ML Engineering", "Software Development Engineering"],
        "preferred_locations": ["Remote (Global)", "Bengaluru"],
        "remote_preference": "remote_first",
        "primary_language": "Python",
        "dsa_language": "C++",
        "technical_interests": ["LLMs", "AI Agents", "Backend Engineering"],
        "portfolio_url": "https://aravind-aariv.netlify.app/",
        "github_url": "https://github.com/aravindaariv0904-collab",
        "change_note": "Confirmed semester 4 CGPA",
    }
    updated = client.put("/api/v1/profile", json=update_payload)
    assert updated.status_code == 200
    u_data = updated.json()
    assert u_data["profile_version"] == 2
    assert u_data["cgpa"] == "8.85"
    assert u_data["cgpa_last_confirmed_at"] is not None
    assert u_data["semester"] == "Semester 4"

    # Version history preserves both v1 and v2
    versions = client.get("/api/v1/profile/versions")
    assert versions.status_code == 200
    v_list = versions.json()
    assert len(v_list) == 2
    assert v_list[0]["profile_version"] == 2
    assert v_list[0]["is_current"] is True
    assert v_list[1]["profile_version"] == 1
    assert v_list[1]["is_current"] is False


def test_skills_projects_and_certifications_crud(client: TestClient) -> None:
    _register_and_auth(client)

    # Create skill
    sk = client.post(
        "/api/v1/profile/skills",
        json={
            "skill_name": "FastAPI",
            "category": "framework",
            "proficiency": "advanced",
            "evidence_url": "https://github.com/aravindaariv0904-collab",
            "verified": True,
        },
    )
    assert sk.status_code == 201
    skill_id = sk.json()["id"]

    # Duplicate skill rejected
    dup = client.post(
        "/api/v1/profile/skills",
        json={"skill_name": "fastapi", "proficiency": "intermediate"},
    )
    assert dup.status_code == 409

    # Create project
    proj = client.post(
        "/api/v1/profile/projects",
        json={
            "project_name": "AARIV Career OS",
            "description": "Autonomous internship discovery and application platform.",
            "technologies": ["Python", "FastAPI", "Next.js", "PostgreSQL"],
            "repository_url": "https://github.com/aravindaariv0904-collab/aariv-internship-",
            "evidence_status": "verified",
        },
    )
    assert proj.status_code == 201
    proj_id = proj.json()["id"]

    # Create certification
    cert = client.post(
        "/api/v1/profile/certifications",
        json={
            "title": "Deep Learning Specialization",
            "issuer": "DeepLearning.AI",
            "issued_date": "2026-08",
            "verified": True,
        },
    )
    assert cert.status_code == 201
    cert_id = cert.json()["id"]

    # Bundle reflects all items
    bundle = client.get("/api/v1/profile").json()
    skill_names = {s["skill_name"] for s in bundle["skills"]}
    assert {"Python", "C++", "FastAPI"}.issubset(skill_names)
    assert len(bundle["projects"]) == 1
    assert len(bundle["certifications"]) == 1

    # Delete each created item
    assert client.delete(f"/api/v1/profile/skills/{skill_id}").status_code == 200
    assert client.delete(f"/api/v1/profile/projects/{proj_id}").status_code == 200
    assert client.delete(f"/api/v1/profile/certifications/{cert_id}").status_code == 200
