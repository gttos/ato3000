import operator
from typing import Annotated, Any

from app.workflows.shared.base_state import BaseWorkflowState


class SupervisorWorkflowState(BaseWorkflowState):
    # Input
    raw_request: str                        # Original free-text from user

    # Document agent output
    extracted_product_type: str | None      # "credit_extension" | "loan" | "account_opening"
    extracted_amount: float | None
    extracted_customer_id: str | None
    document_confidence: float | None       # 0.0-1.0
    document_ambiguous: bool               # True if confidence < 0.7

    # Customer data (loaded after document extraction)
    customer: dict[str, Any] | None

    # Risk agent output
    risk_score: int | None
    risk_label: str | None
    risk_explanation: str | None           # LLM-generated explanation

    # Compliance agent output
    compliance_passed: bool | None
    compliance_blocking_rules: list[str]

    # Supervisor routing control
    current_agent: str | None              # which agent ran last
    next_agent: str | None                 # which agent runs next (supervisor decision)
    completed_agents: Annotated[list[str], operator.add]

    # HITL
    human_decision: dict[str, Any] | None
    routing_signal: str | None

    # Final output
    final_summary: str | None
    final_decision: str | None             # "approved" | "rejected" | "referred"
