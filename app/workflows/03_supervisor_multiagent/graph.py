from langgraph.graph import END, START, StateGraph

from app.observability.audit import AuditLogger
from app.ports.customer_repository import CustomerRepository
from app.ports.llm import LLMGateway
from app.ports.risk_service import RiskScoringService

from .agents import (
    make_compliance_agent,
    make_document_agent,
    make_human_review_agent,
    make_load_customer_node,
    make_risk_agent,
    make_summary_agent,
)
from .nodes import supervisor_route
from .state import SupervisorWorkflowState


def build_supervisor_multiagent_graph(
    customer_repo: CustomerRepository,
    risk_service: RiskScoringService,
    llm_gateway: LLMGateway,
    audit: AuditLogger,
    checkpointer=None,
):
    workflow = StateGraph(SupervisorWorkflowState)

    workflow.add_node("document_agent", make_document_agent(llm_gateway, audit))
    workflow.add_node("load_customer", make_load_customer_node(customer_repo, audit))
    workflow.add_node("risk_agent", make_risk_agent(risk_service, llm_gateway, audit))
    workflow.add_node("compliance_agent", make_compliance_agent(audit))
    workflow.add_node("summary_agent", make_summary_agent(llm_gateway, audit))
    workflow.add_node("human_review_agent", make_human_review_agent(audit))

    def supervisor_hub(state: SupervisorWorkflowState):
        return {}

    workflow.add_node("supervisor", supervisor_hub)

    workflow.add_edge(START, "document_agent")
    workflow.add_edge("document_agent", "load_customer")
    workflow.add_edge("load_customer", "supervisor")

    workflow.add_conditional_edges(
        "supervisor",
        supervisor_route,
        {
            "risk_agent": "risk_agent",
            "compliance_agent": "compliance_agent",
            "human_review_agent": "human_review_agent",
            "summary_agent": "summary_agent",
            "error": END,
        },
    )

    workflow.add_edge("risk_agent", "supervisor")
    workflow.add_edge("compliance_agent", "supervisor")
    workflow.add_edge("human_review_agent", "supervisor")
    workflow.add_edge("summary_agent", END)

    return workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review_agent"],
    )
