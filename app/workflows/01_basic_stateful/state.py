from typing import Any

from app.workflows.shared.base_state import BaseWorkflowState


class BasicWorkflowState(BaseWorkflowState):
    message: str
    intent: str | None
    intent_confidence: float | None
    extracted_entities: dict[str, Any]
    validation_result: str | None
    missing_fields: list[str]
    routing_signal: str | None
    response: str | None
