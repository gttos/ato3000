from typing import Any

from langchain_core.tools import BaseTool
from pydantic import Field

from app.domain.credit_review.entities import Customer, RiskResult
from app.observability.audit import track_tool_call


class ComplianceTool(BaseTool):
    name: str = "compliance_check"
    description: str = "Check compliance policy for a customer."

    compliance_service: Any = Field(exclude=True)
    audit: Any = Field(exclude=True)

    def _run(
        self, customer_data: dict[str, Any], risk_data: dict[str, Any]
    ) -> dict[str, Any]:
        raise NotImplementedError("Use _arun instead")

    @track_tool_call("compliance_check")
    async def _arun(
        self, customer_data: dict[str, Any], risk_data: dict[str, Any]
    ) -> dict[str, Any]:
        customer = Customer(**customer_data)
        risk = RiskResult(**risk_data)

        result = self.compliance_service.check(customer, risk)
        return result.model_dump()
