from langgraph.graph import END, START, StateGraph

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway

from .nodes import (
    make_ask_missing_info_node,
    make_classify_intent_node,
    make_extract_entities_node,
    make_generate_response_node,
    make_validate_data_node,
)
from .state import BasicWorkflowState


def route_after_validation(state: BasicWorkflowState) -> str:
    # Just returning the routing signal so we can route directly to nodes.
    # The dictionary mapping in add_conditional_edges will point these values
    # to the actual node names.
    return state.get("routing_signal", "missing_info")


def create_graph(llm_gateway: LLMGateway, audit: AuditLogger):
    graph = StateGraph(BasicWorkflowState)

    graph.add_node("classify_intent", make_classify_intent_node(llm_gateway, audit))
    graph.add_node("extract_entities", make_extract_entities_node(llm_gateway, audit))
    graph.add_node("validate_data", make_validate_data_node(audit))
    graph.add_node("ask_missing_info", make_ask_missing_info_node(llm_gateway, audit))
    graph.add_node("generate_response", make_generate_response_node(llm_gateway, audit))

    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", "extract_entities")
    graph.add_edge("extract_entities", "validate_data")

    graph.add_conditional_edges(
        "validate_data",
        route_after_validation,
        {"missing_info": "ask_missing_info", "complete": "generate_response"},
    )

    graph.add_edge("ask_missing_info", END)
    graph.add_edge("generate_response", END)

    return graph.compile()
