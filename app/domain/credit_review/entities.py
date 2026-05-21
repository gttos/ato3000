from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Customer(BaseModel):
    customer_id: str
    name: str
    monthly_income: float
    current_debt: float
    credit_history_months: int
    missed_payments_last_12m: int
    status: Literal["active", "inactive", "blocked"]

    @property
    def debt_ratio(self) -> float:
        if self.monthly_income == 0:
            return 1.0
        return self.current_debt / self.monthly_income


class RiskResult(BaseModel):
    customer_id: str
    risk_score: int              # 0-100
    risk_label: Literal["low", "medium", "high", "very_high"]
    factors: list[dict]
    computed_at: datetime


class PolicyResult(BaseModel):
    approved: bool
    reason: str
    conditions: list[str] = []  # e.g. ["requires_collateral"]
    blocking_rules: list[str] = []
