import operator
from typing import Annotated, Any

from typing_extensions import TypedDict


class BaseWorkflowState(TypedDict):
    run_id: str
    correlation_id: str
    workflow_type: str
    input: dict[str, Any]
    errors: Annotated[list[dict], operator.add]
    audit_events: Annotated[list[dict], operator.add]
    status: str
    metadata: dict[str, Any]
