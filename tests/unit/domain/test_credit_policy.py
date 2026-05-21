from datetime import UTC, datetime

import pytest

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.policies import CreditPolicy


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


def test_credit_policy_approves_good_customer(base_customer, base_risk):
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is True
    assert result.reason == "POLICY_PASSED"
    assert len(result.blocking_rules) == 0


def test_credit_policy_rejects_high_debt_ratio(base_customer, base_risk):
    base_customer.current_debt = 4500
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is False
    assert result.reason == "POLICY_FAILED"
    assert "DEBT_RATIO_EXCEEDED" in result.blocking_rules


def test_credit_policy_rejects_insufficient_history(base_customer, base_risk):
    base_customer.credit_history_months = 3
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is False
    assert "INSUFFICIENT_CREDIT_HISTORY" in result.blocking_rules


def test_credit_policy_rejects_excessive_missed_payments(base_customer, base_risk):
    base_customer.missed_payments_last_12m = 4
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is False
    assert "EXCESSIVE_MISSED_PAYMENTS" in result.blocking_rules


def test_credit_policy_rejects_inactive_customer(base_customer, base_risk):
    base_customer.status = "inactive"
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is False
    assert "CUSTOMER_NOT_ACTIVE" in result.blocking_rules


def test_credit_policy_multiple_blocking_rules(base_customer, base_risk):
    base_customer.current_debt = 4500
    base_customer.status = "inactive"
    result = CreditPolicy.evaluate(base_customer, base_risk)
    assert result.approved is False
    assert len(result.blocking_rules) == 2
    assert "DEBT_RATIO_EXCEEDED" in result.blocking_rules
    assert "CUSTOMER_NOT_ACTIVE" in result.blocking_rules
