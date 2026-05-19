from typing import Any

from pydantic import BaseModel, Field


class RunWorkflowCommand(BaseModel):
    workflow_type: str
    input_data: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = None
