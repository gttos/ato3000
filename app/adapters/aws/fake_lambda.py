from datetime import UTC, datetime

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.exceptions import (
    RiskInvalidResponseError,
    RiskServiceError,
    RiskServiceTimeoutError,
)
from app.ports.risk_service import RiskScoringService


class FakeLambdaRiskScoringService(RiskScoringService):
    def calculate(self, customer: Customer, context: dict | None = None) -> RiskResult:
        ctx = context or {}

        if ctx.get("simulate_timeout") or customer.name == "TIMEOUT_SIM":
            raise RiskServiceTimeoutError(timeout_ms=3000)
        if ctx.get("simulate_error") or customer.name == "ERROR_SIM":
            raise RiskServiceError("Lambda internal error: service unavailable")
        if ctx.get("simulate_invalid_response") or customer.name == "INVALID_SIM":
            raise RiskInvalidResponseError("Lambda returned unparseable JSON")

        score = self._compute_score(customer)
        return RiskResult(
            customer_id=customer.customer_id,
            risk_score=score,
            risk_label=self._label(score),
            factors=self._factors(customer),
            computed_at=datetime.now(UTC),
        )

    def _compute_score(self, customer: Customer) -> int:
        score = 0
        score += int(customer.debt_ratio * 50)
        score += min(20, customer.missed_payments_last_12m * 5)
        score += max(0, 20 - customer.credit_history_months // 3)
        return min(100, score)

    def _label(self, score: int) -> str:
        if score <= 30:
            return "low"
        if score <= 60:
            return "medium"
        if score <= 80:
            return "high"
        return "very_high"

    def _factors(self, customer: Customer) -> list[dict]:
        return []
