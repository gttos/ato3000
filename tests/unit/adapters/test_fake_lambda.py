import pytest

from app.adapters.aws.fake_lambda import FakeLambdaRiskScoringService
from app.domain.credit_review.entities import Customer
from app.domain.credit_review.exceptions import (
    RiskInvalidResponseError,
    RiskServiceError,
    RiskServiceTimeoutError,
)


@pytest.fixture
def fake_lambda():
    return FakeLambdaRiskScoringService()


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


def test_fake_lambda_returns_low_score_for_good_customer(fake_lambda, base_customer):
    result = fake_lambda.calculate(base_customer)
    assert result.customer_id == base_customer.customer_id
    assert result.risk_label == "low"


def test_fake_lambda_returns_high_score_for_bad_customer(fake_lambda, base_customer):
    base_customer.current_debt = 4500
    base_customer.missed_payments_last_12m = 4
    base_customer.credit_history_months = 3
    result = fake_lambda.calculate(base_customer)
    assert result.risk_score == 84
    assert result.risk_label == "very_high"


def test_fake_lambda_raises_timeout_error(fake_lambda, base_customer):
    with pytest.raises(RiskServiceTimeoutError) as exc_info:
        fake_lambda.calculate(base_customer, context={"simulate_timeout": True})
    assert exc_info.value.timeout_ms == 3000


def test_fake_lambda_raises_service_error(fake_lambda, base_customer):
    with pytest.raises(RiskServiceError):
        fake_lambda.calculate(base_customer, context={"simulate_error": True})


def test_fake_lambda_raises_invalid_response(fake_lambda, base_customer):
    with pytest.raises(RiskInvalidResponseError):
        fake_lambda.calculate(
            base_customer, context={"simulate_invalid_response": True}
        )
