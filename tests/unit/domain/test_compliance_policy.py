from datetime import UTC, datetime

import pytest

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.policies import CompliancePolicy


@pytest.fixture
def base_customer():
    return Customer(
        customer_id="C123",
        name="Test User",
        monthly_income=5000,
        current_debt=1000,
        credit_history_months=12,
        missed_payments_last_12m=0,
        status="active",
    )


@pytest.fixture
def base_risk():
    return RiskResult(
        customer_id="C123",
        risk_score=30,
        risk_label="low",
        factors=[],
        computed_at=datetime.now(UTC),
    )


def test_compliance_policy_passes_good_customer(base_customer, base_risk):
    result = CompliancePolicy.check(base_customer, base_risk)
    assert result.approved is True
    assert result.reason == "COMPLIANCE_PASSED"
    assert len(result.blocking_rules) == 0


def test_compliance_policy_blocks_very_high_risk(base_customer, base_risk):
    base_risk.risk_score = 95
    result = CompliancePolicy.check(base_customer, base_risk)
    assert result.approved is False
    assert result.reason == "COMPLIANCE_FAILED"
    assert "RISK_SCORE_TOO_HIGH_FOR_AUTO_APPROVAL" in result.blocking_rules


def test_compliance_policy_blocks_blocked_customer(base_customer, base_risk):
    base_customer.status = "blocked"
    result = CompliancePolicy.check(base_customer, base_risk)
    assert result.approved is False
    assert "CUSTOMER_BLOCKED_BY_COMPLIANCE" in result.blocking_rules


def test_compliance_policy_passes_high_risk_borderline(base_customer, base_risk):
    base_risk.risk_score = 90
    result = CompliancePolicy.check(base_customer, base_risk)
    assert result.approved is True
