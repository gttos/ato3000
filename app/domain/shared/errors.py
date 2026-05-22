from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel


class WorkflowErrorCode(StrEnum):
    CUSTOMER_NOT_FOUND = "CUSTOMER_NOT_FOUND"
    CUSTOMER_DATA_INVALID = "CUSTOMER_DATA_INVALID"
    RISK_SERVICE_TIMEOUT = "RISK_SERVICE_TIMEOUT"
    RISK_SERVICE_ERROR = "RISK_SERVICE_ERROR"
    RISK_INVALID_RESPONSE = "RISK_INVALID_RESPONSE"
    COMPLIANCE_POLICY_VIOLATION = "COMPLIANCE_POLICY_VIOLATION"
    LLM_INVALID_JSON = "LLM_INVALID_JSON"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    MISSING_REQUIRED_DATA = "MISSING_REQUIRED_DATA"
    WORKFLOW_TYPE_NOT_FOUND = "WORKFLOW_TYPE_NOT_FOUND"


class WorkflowError(BaseModel):
    code: str
    message: str
    node: str | None = None
    retryable: bool = False
    severity: Literal["info", "warning", "error", "critical"] = "error"
    metadata: dict[str, Any] = {}


class WorkflowEventType(StrEnum):
    NODE_STARTED = "node.started"
    NODE_COMPLETED = "node.completed"
    NODE_FAILED = "node.failed"
    TOOL_CALLED = "tool.called"
