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


class ResumeWorkflowRunRequest(BaseModel):
    approved: bool
    reviewer_id: str
    notes: str | None = None


class WorkflowEventSchema(BaseModel):
    event_id: str
    run_id: str
    correlation_id: str
    workflow_type: str
    node: str | None = None
    event_type: str
    status: str | None = None
    timestamp: datetime
    duration_ms: int | None = None
    metadata: dict[str, Any] = {}

    class Config:
        from_attributes = True
        # Populate by name / alias so metadata_ resolves to metadata
        populate_by_name = True


class WorkflowEventsResponse(BaseModel):
    events: list[WorkflowEventSchema]
