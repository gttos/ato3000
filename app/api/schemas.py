from datetime import datetime
from typing import Any

from pydantic import BaseModel


class CreateWorkflowRunRequest(BaseModel):
    workflow_type: str
    input: dict[str, Any]
    metadata: dict[str, Any] = {}


class WorkflowRunResponse(BaseModel):
    run_id: str
    workflow_type: str
    status: str
    correlation_id: str
    created_at: datetime
    result: dict[str, Any] | None = None
    errors: list[dict[str, Any]] = []


class WorkflowRunQueuedResponse(BaseModel):
    run_id: str
    status: str
    correlation_id: str
    links: dict[str, str]
