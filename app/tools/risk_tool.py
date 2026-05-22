from typing import Any

from langchain_core.tools import BaseTool
from pydantic import Field

from app.domain.credit_review.entities import Customer
from app.domain.credit_review.exceptions import (
    RiskInvalidResponseError,
    RiskServiceError,
    RiskServiceTimeoutError,
)
from app.observability.audit import track_tool_call


class RiskScoreTool(BaseTool):
    name: str = "risk_score"
    description: str = "Calculate risk score for a given customer."

    risk_service: Any = Field(exclude=True)
    audit: Any = Field(exclude=True)

    def _run(self, customer_data: dict[str, Any]) -> dict[str, Any] | str:
        raise NotImplementedError("Use _arun instead")

    @track_tool_call("risk_score")
    async def _arun(self, customer_data: dict[str, Any]) -> dict[str, Any] | str:
        customer = Customer(**customer_data)

        try:
            result = self.risk_service.calculate(customer)
            return result.model_dump()
        except RiskServiceTimeoutError:
            return "RISK_SERVICE_TIMEOUT"
        except RiskServiceError:
            return "RISK_SERVICE_ERROR"
        except RiskInvalidResponseError:
            return "RISK_INVALID_RESPONSE"
