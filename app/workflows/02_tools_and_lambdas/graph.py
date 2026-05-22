from langgraph.graph import END, START, StateGraph

from app.observability.audit import AuditLogger
from app.ports.customer_repository import CustomerRepository
from app.ports.risk_service import RiskScoringService

from .nodes import (
    make_ask_missing_info_node,
    make_calculate_risk_node,
    make_check_compliance_node,
    make_generate_manager_summary_node,
    make_generate_rejection_summary_node,
    make_load_customer_node,
    make_require_human_review_node,
)
from .state import ToolsWorkflowState


def router(state: ToolsWorkflowState) -> str:
    signal = state.get("routing_signal")
    if signal:
        return signal
    return "next"


def build_tools_and_lambdas_graph(
    customer_repo: CustomerRepository,
    risk_service: RiskScoringService,
    audit: AuditLogger,
    checkpointer=None,
):
    workflow = StateGraph(ToolsWorkflowState)

    workflow.add_node("load_customer", make_load_customer_node(customer_repo, audit))
    workflow.add_node("calculate_risk", make_calculate_risk_node(risk_service, audit))
    workflow.add_node("check_compliance", make_check_compliance_node(audit))
    workflow.add_node(
        "require_human_review_node", make_require_human_review_node(audit)
    )
    workflow.add_node(
        "generate_rejection_summary", make_generate_rejection_summary_node(audit)
    )
    workflow.add_node(
        "generate_manager_summary", make_generate_manager_summary_node(audit)
    )
    workflow.add_node("ask_missing_info", make_ask_missing_info_node(audit))

    workflow.add_edge(START, "load_customer")

    workflow.add_conditional_edges(
        "load_customer",
        router,
        {
            "missing_info": "ask_missing_info",
            "next": "calculate_risk",
        },
    )

    workflow.add_conditional_edges(
        "calculate_risk",
        router,
        {
            "error": END,
            "next": "check_compliance",
        },
    )

    workflow.add_conditional_edges(
        "check_compliance",
        router,
        {
            "require_human_review": "require_human_review_node",
            "rejected": "generate_rejection_summary",
            "approved": "generate_manager_summary",
        },
    )

    workflow.add_conditional_edges(
        "require_human_review_node",
        router,
        {
            "human_approved": "generate_manager_summary",
            "human_rejected": "generate_rejection_summary",
        },
    )
    workflow.add_edge("generate_rejection_summary", END)
    workflow.add_edge("generate_manager_summary", END)
    workflow.add_edge("ask_missing_info", END)

    return workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["require_human_review_node"],
    )
