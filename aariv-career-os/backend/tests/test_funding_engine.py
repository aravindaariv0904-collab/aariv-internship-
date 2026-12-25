"""Phase 3 tests: deterministic Funding, Expense Calculator, and Priority Classification Engine."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.schemas.assessment import FundingCalculationInput
from app.services.funding_engine import calculate_funding_pure


def test_priority_1_paid_remote_internship() -> None:
    result = calculate_funding_pure(
        FundingCalculationInput(
            currency="USD",
            work_mode="remote",
            country="USA",
            internship_type="private",
            confirmed_stipend=Decimal("2500.00"),
        )
    )
    assert result.funding_status == "PAID_REMOTE"
    assert result.priority_rank == 1
    assert result.policy_action == "AUTO_SUBMIT_ELIGIBLE"
    assert result.net_financial_benefit == Decimal("2500.00")
    assert result.requires_explicit_approval is False
    assert result.excluded is False


def test_priority_2_fully_funded_international() -> None:
    result = calculate_funding_pure(
        FundingCalculationInput(
            currency="CHF",
            work_mode="onsite",
            country="Switzerland",
            internship_type="research",
            confirmed_stipend=Decimal("4500.00"),
            confirmed_travel_support=Decimal("1400.00"),
            confirmed_accommodation_support=Decimal("2200.00"),
            other_confirmed_support=Decimal("500.00"),
            flight_cost=Decimal("1200.00"),
            visa_cost=Decimal("250.00"),
            insurance_cost=Decimal("250.00"),
            accommodation_cost=Decimal("2200.00"),
            food_cost=Decimal("1200.00"),
            local_transport_cost=Decimal("200.00"),
            travel_coverage_confirmed=True,
            accommodation_coverage_confirmed=True,
        )
    )
    assert result.funding_status == "FULLY_FUNDED"
    assert result.priority_rank == 2
    assert result.policy_action == "AUTO_SUBMIT_ELIGIBLE"
    assert result.total_confirmed_support == Decimal("8600.00")
    assert result.unavoidable_expenses == Decimal("5300.00")
    assert result.net_financial_benefit == Decimal("3300.00")
    assert result.requires_explicit_approval is False


def test_priority_3_paid_government_and_excluded_unpaid_aicte() -> None:
    paid_gov = calculate_funding_pure(
        FundingCalculationInput(
            currency="INR",
            work_mode="onsite",
            country="India",
            internship_type="aicte",
            confirmed_stipend=Decimal("20000.00"),
        )
    )
    assert paid_gov.funding_status == "PAID_GOVERNMENT"
    assert paid_gov.priority_rank == 3
    assert paid_gov.policy_action == "AUTO_SUBMIT_ELIGIBLE"
    assert paid_gov.excluded is False

    unpaid_aicte = calculate_funding_pure(
        FundingCalculationInput(
            currency="INR",
            work_mode="remote",
            country="India",
            internship_type="aicte",
            confirmed_stipend=Decimal("0.00"),
        )
    )
    assert unpaid_aicte.funding_status == "UNPAID_EXCLUDED"
    assert unpaid_aicte.priority_rank is None
    assert unpaid_aicte.policy_action == "REJECT"
    assert unpaid_aicte.excluded is True


def test_priority_4_paid_india_onsite_logistics_check() -> None:
    ok_loc = calculate_funding_pure(
        FundingCalculationInput(
            currency="INR",
            work_mode="hybrid",
            country="India",
            internship_type="private",
            confirmed_stipend=Decimal("35000.00"),
            location_matches_preference=True,
        )
    )
    assert ok_loc.funding_status == "PAID_ONSITE"
    assert ok_loc.priority_rank == 4
    assert ok_loc.policy_action == "AUTO_SUBMIT_IF_LOGISTICS_OK"
    assert ok_loc.requires_explicit_approval is False

    bad_loc = calculate_funding_pure(
        FundingCalculationInput(
            currency="INR",
            work_mode="onsite",
            country="India",
            internship_type="private",
            confirmed_stipend=Decimal("35000.00"),
            location_matches_preference=False,
        )
    )
    assert bad_loc.funding_status == "PAID_ONSITE"
    assert bad_loc.priority_rank == 4
    assert bad_loc.policy_action == "REQUEST_APPROVAL"
    assert bad_loc.requires_explicit_approval is True


def test_priority_5_partially_funded_and_priority_6_unfunded_international() -> None:
    partial = calculate_funding_pure(
        FundingCalculationInput(
            currency="EUR",
            work_mode="onsite",
            country="Germany",
            internship_type="private",
            confirmed_stipend=Decimal("1200.00"),
            flight_cost=Decimal("900.00"),
            visa_cost=Decimal("150.00"),
            insurance_cost=Decimal("200.00"),
            accommodation_cost=Decimal("1800.00"),
            food_cost=Decimal("600.00"),
            local_transport_cost=Decimal("120.00"),
            travel_coverage_confirmed=False,
            accommodation_coverage_confirmed=False,
        )
    )
    assert partial.funding_status == "PARTIALLY_FUNDED"
    assert partial.priority_rank == 5
    assert partial.policy_action == "REQUEST_APPROVAL"
    assert partial.net_financial_benefit == Decimal("-2570.00")
    assert partial.requires_explicit_approval is True

    unfunded = calculate_funding_pure(
        FundingCalculationInput(
            currency="USD",
            work_mode="onsite",
            country="USA",
            internship_type="research",
            confirmed_stipend=Decimal("0.00"),
            flight_cost=Decimal("1500.00"),
            visa_cost=Decimal("350.00"),
            accommodation_cost=Decimal("2400.00"),
        )
    )
    assert unfunded.funding_status == "UNFUNDED_TRAVEL_REQUIRED"
    assert unfunded.priority_rank == 6
    assert unfunded.policy_action == "MANUAL_APPROVAL_ONLY"
    assert unfunded.net_financial_benefit == Decimal("-4250.00")
    assert unfunded.requires_explicit_approval is True


def test_unconfirmed_stipend_excluded_from_guaranteed_support() -> None:
    result = calculate_funding_pure(
        FundingCalculationInput(
            currency="USD",
            work_mode="remote",
            country="USA",
            stipend_is_confirmed=False,
            confirmed_stipend=Decimal("2000.00"),
        )
    )
    assert result.total_confirmed_support == Decimal("0.00")
    assert result.funding_status == "FUNDING_UNKNOWN"
    assert result.requires_explicit_approval is True
    assert any("unconfirmed" in a.lower() for a in result.assumptions)


def test_funding_api_and_history_persistence(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "fund-api@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert res.status_code == 201

    seeded = client.post("/api/v1/opportunities/seed-samples").json()["items"]
    eth = next(i for i in seeded if "ETH Zurich" in i["employer_name"])
    aicte = next(i for i in seeded if "AICTE" in i["employer_name"])

    eth_eval = client.post(f"/api/v1/opportunities/{eth['id']}/evaluate-funding")
    assert eth_eval.status_code == 200
    assert eth_eval.json()["funding_status"] == "FULLY_FUNDED"
    assert eth_eval.json()["priority_rank"] == 2

    aicte_eval = client.post(f"/api/v1/opportunities/{aicte['id']}/evaluate-funding")
    assert aicte_eval.status_code == 200
    assert aicte_eval.json()["funding_status"] == "UNPAID_EXCLUDED"
    assert aicte_eval.json()["excluded"] is True

    # Standalone calculator endpoint
    calc = client.post(
        "/api/v1/funding/calculate",
        json={
            "currency": "INR",
            "work_mode": "remote",
            "country": "India",
            "confirmed_stipend": "30000.00",
        },
    )
    assert calc.status_code == 200
    assert calc.json()["funding_status"] == "PAID_REMOTE"
    assert calc.json()["priority_rank"] == 1

    # Persisted funding history
    hist = client.get(f"/api/v1/opportunities/{eth['id']}/funding-history")
    assert hist.status_code == 200
    assert len(hist.json()) == 1
