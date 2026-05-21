from typing import Protocol

from app.domain.credit_review.entities import Customer, RiskResult


class RiskScoringService(Protocol):
    def calculate(
        self, customer: Customer, context: dict | None = None
    ) -> RiskResult: ...
