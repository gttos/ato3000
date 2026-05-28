from langgraph.graph import END, START, StateGraph

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway

from .agents import (
    make_generate_holistic_insight_node,
    make_rewrite_insight_node,
    make_validate_message_node,
)
from .nodes import (
    detect_patterns_node,
    fallback_safe_message_node,
    finalize_insight_node,
    insufficient_data_message_node,
    rank_signals_node,
    route_after_sufficiency,
    route_after_validation,
    sanitize_input_node,
    validate_sufficiency_node,
)
from .state import HolisticInsightState


def build_holistic_insight_graph(
    llm_gateway: LLMGateway,
    audit: AuditLogger,
):
    """
    Construye el grafo del workflow de análisis holístico de perfil MDL.

    Este workflow NO tiene checkpointer ni HITL en el MVP.
    Es síncrono: recibe el JSON completo, genera el insight y retorna.

    Grafo:
        START
          ↓
        sanitize_input
          ↓
        validate_sufficiency
          ↓ [conditional: route_after_sufficiency]
          ├── insufficient_data → insufficient_data_message → END
          ├── error → END
          └── continue
                ↓
            detect_patterns
                ↓
            rank_signals
                ↓
            generate_holistic_insight    (LLM Call #1)
                ↓
            validate_message             (determinista + LLM Call #2 condicional)
                ↓ [conditional: route_after_validation]
                ├── finalize → finalize_insight → END
                ├── rewrite  → rewrite_insight → validate_message (loop)
                ├── fallback → fallback_safe_message → END
                └── error    → END
    """
    workflow = StateGraph(HolisticInsightState)

    # ── Nodos Deterministas ──────────────────────────────────────────────────
    workflow.add_node("sanitize_input", sanitize_input_node)
    workflow.add_node("validate_sufficiency", validate_sufficiency_node)
    workflow.add_node("detect_patterns", detect_patterns_node)
    workflow.add_node("rank_signals", rank_signals_node)
    workflow.add_node("insufficient_data_message", insufficient_data_message_node)
    workflow.add_node("finalize_insight", finalize_insight_node)
    workflow.add_node("fallback_safe_message", fallback_safe_message_node)

    # ── Nodos con LLM ────────────────────────────────────────────────────────
    workflow.add_node(
        "generate_holistic_insight",
        make_generate_holistic_insight_node(llm_gateway, audit),
    )
    workflow.add_node(
        "validate_message",
        make_validate_message_node(llm_gateway, audit),
    )
    workflow.add_node(
        "rewrite_insight",
        make_rewrite_insight_node(llm_gateway, audit),
    )

    # ── Aristas Directas ─────────────────────────────────────────────────────
    workflow.add_edge(START, "sanitize_input")
    workflow.add_edge("sanitize_input", "validate_sufficiency")

    workflow.add_edge("detect_patterns", "rank_signals")
    workflow.add_edge("rank_signals", "generate_holistic_insight")
    workflow.add_edge("generate_holistic_insight", "validate_message")
    workflow.add_edge("rewrite_insight", "validate_message")

    workflow.add_edge("insufficient_data_message", END)
    workflow.add_edge("finalize_insight", END)
    workflow.add_edge("fallback_safe_message", END)

    # ── Aristas Condicionales ─────────────────────────────────────────────────
    workflow.add_conditional_edges(
        "validate_sufficiency",
        route_after_sufficiency,
        {
            "insufficient_data": "insufficient_data_message",
            "continue": "detect_patterns",
            "error": END,
        },
    )

    workflow.add_conditional_edges(
        "validate_message",
        route_after_validation,
        {
            "finalize": "finalize_insight",
            "rewrite": "rewrite_insight",
            "fallback": "fallback_safe_message",
            "error": END,
        },
    )

    return workflow.compile()
