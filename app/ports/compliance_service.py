from typing import Protocol

from app.domain.credit_review.entities import Customer, PolicyResult, RiskResult


class ComplianceService(Protocol):
    def check(self, customer: Customer, risk: RiskResult) -> PolicyResult:
        ...
