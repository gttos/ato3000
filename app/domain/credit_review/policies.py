from app.domain.credit_review.entities import Customer, PolicyResult, RiskResult


class CreditPolicy:
    DEBT_RATIO_LIMIT = 0.80
    MIN_CREDIT_HISTORY_MONTHS = 6
    MAX_MISSED_PAYMENTS = 3

    @classmethod
    def evaluate(cls, customer: Customer, risk: RiskResult) -> PolicyResult:
        blocking_rules = []
        if customer.debt_ratio > cls.DEBT_RATIO_LIMIT:
            blocking_rules.append("DEBT_RATIO_EXCEEDED")
        if customer.credit_history_months < cls.MIN_CREDIT_HISTORY_MONTHS:
            blocking_rules.append("INSUFFICIENT_CREDIT_HISTORY")
        if customer.missed_payments_last_12m > cls.MAX_MISSED_PAYMENTS:
            blocking_rules.append("EXCESSIVE_MISSED_PAYMENTS")
        if customer.status != "active":
            blocking_rules.append("CUSTOMER_NOT_ACTIVE")
        approved = len(blocking_rules) == 0
        return PolicyResult(
            approved=approved,
            reason="POLICY_PASSED" if approved else "POLICY_FAILED",
            blocking_rules=blocking_rules,
        )


class CompliancePolicy:
    @classmethod
    def check(cls, customer: Customer, risk: RiskResult) -> PolicyResult:
        blocking_rules = []
        if risk.risk_score > 90:
            blocking_rules.append("RISK_SCORE_TOO_HIGH_FOR_AUTO_APPROVAL")
        if customer.status == "blocked":
            blocking_rules.append("CUSTOMER_BLOCKED_BY_COMPLIANCE")
        approved = len(blocking_rules) == 0
        return PolicyResult(
            approved=approved,
            reason="COMPLIANCE_PASSED" if approved else "COMPLIANCE_FAILED",
            blocking_rules=blocking_rules,
        )
