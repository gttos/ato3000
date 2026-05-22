import operator
from typing import Annotated, Any, TypedDict


class ToolsWorkflowState(TypedDict):
    run_id: str
    correlation_id: str
    workflow_type: str
    input: dict[str, Any]
    errors: Annotated[list[dict], operator.add]
    audit_events: Annotated[list[dict], operator.add]
    status: str
    metadata: dict[str, Any]

    # Workflow specific state
    customer: dict[str, Any] | None
    risk_result: dict[str, Any] | None
    policy_result: dict[str, Any] | None
    routing_signal: str | None
    decision: str | None
    human_decision: dict[str, Any] | None
