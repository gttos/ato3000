from .state import SupervisorWorkflowState


def supervisor_route(state: SupervisorWorkflowState) -> str:
    """Pure routing function. Returns next node name."""
    completed = set(state.get("completed_agents", []))
    risk_score = state.get("risk_score")
    document_ambiguous = state.get("document_ambiguous", False)

    # Check if there are errors (like CUSTOMER_NOT_FOUND or timeouts)
    if state.get("errors"):
        return "error"

    # Check if we just completed human review
    if "human_review_agent" in completed:
        return "summary_agent"

    # If document extraction was ambiguous, escalate immediately
    if (
        document_ambiguous
        and "document_agent" in completed
        and "human_review_agent" not in completed
    ):
        return "human_review_agent"

    # Run risk agent first (if not done)
    if "risk_agent" not in completed:
        return "risk_agent"

    # Run compliance after risk
    if "compliance_agent" not in completed:
        return "compliance_agent"

    # If high risk, pause for human review
    if (
        risk_score is not None
        and risk_score > 80
        and "human_review_agent" not in completed
    ):
        return "human_review_agent"

    # All agents done, generate summary
    return "summary_agent"
