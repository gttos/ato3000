from langgraph.graph import END, START, StateGraph

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway

from .agents import (
    make_analyze_emotional_pulse_node,
    make_analyze_attraction_dna_node,
    make_analyze_conversion_funnel_node,
    make_analyze_bonding_dynamics_node,
    make_analyze_personal_evolution_node,
    make_rewrite_insight_node,
    make_synthesize_report_node,
    make_validate_message_node,
)
from .nodes import (
    fallback_safe_message_node,
    finalize_insight_node,
    insufficient_data_message_node,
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

    Este workflow implementa un patrón Fan-Out / Fan-In (Map-Reduce en paralelo)
    para analizar diferentes dimensiones de las estadísticas antes de sintetizar un
    resultado final.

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
             (Fan-Out)
             ├── analyze_conversion
             ├── analyze_zodiac
             ├── analyze_activity
             └── analyze_commitment
                 ↓ (Fan-In)
            synthesize_report
                 ↓
            validate_message             (determinista + LLM evaluador)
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
    workflow.add_node("insufficient_data_message", insufficient_data_message_node)
    workflow.add_node("finalize_insight", finalize_insight_node)
    workflow.add_node("fallback_safe_message", fallback_safe_message_node)

    # ── Nodos Analizadores (Map) ─────────────────────────────────────────────
    workflow.add_node("analyze_emotional_pulse", make_analyze_emotional_pulse_node(llm_gateway, audit))
    workflow.add_node("analyze_attraction_dna", make_analyze_attraction_dna_node(llm_gateway, audit))
    workflow.add_node("analyze_conversion_funnel", make_analyze_conversion_funnel_node(llm_gateway, audit))
    workflow.add_node("analyze_bonding_dynamics", make_analyze_bonding_dynamics_node(llm_gateway, audit))
    workflow.add_node("analyze_personal_evolution", make_analyze_personal_evolution_node(llm_gateway, audit))

    # ── Nodos de Síntesis y Validación (Reduce) ──────────────────────────────
    workflow.add_node("synthesize_report", make_synthesize_report_node(llm_gateway, audit))
    workflow.add_node("validate_message", make_validate_message_node(llm_gateway, audit))
    workflow.add_node("rewrite_insight", make_rewrite_insight_node(llm_gateway, audit))

    # ── Aristas Directas ─────────────────────────────────────────────────────
    workflow.add_edge(START, "sanitize_input")
    workflow.add_edge("sanitize_input", "validate_sufficiency")

    # Fan-Out (estas aristas se añaden condicionalmente desde validate_sufficiency,
    # pero como es condicional, la conexión real está en el router condicional abajo)
    
    # Fan-In (conectar todos los analizadores al sintetizador)
    workflow.add_edge("analyze_emotional_pulse", "synthesize_report")
    workflow.add_edge("analyze_attraction_dna", "synthesize_report")
    workflow.add_edge("analyze_conversion_funnel", "synthesize_report")
    workflow.add_edge("analyze_bonding_dynamics", "synthesize_report")
    workflow.add_edge("analyze_personal_evolution", "synthesize_report")

    # Validación y Cierre
    workflow.add_edge("synthesize_report", "validate_message")
    workflow.add_edge("rewrite_insight", "validate_message")

    workflow.add_edge("insufficient_data_message", END)
    workflow.add_edge("finalize_insight", END)
    workflow.add_edge("fallback_safe_message", END)

    # ── Aristas Condicionales ─────────────────────────────────────────────────
    
    # Para hacer Fan-Out condicional, devolvemos una lista de nodos destino
    # en la función de enrutamiento o mapeamos a un subgrafo.
    # En LangGraph, si devolvemos una lista de nodos, ejecuta todos en paralelo.
    
    def route_to_analyzers(state: HolisticInsightState) -> list[str] | str:
        res = route_after_sufficiency(state)
        if res == "continue":
            return [
                "analyze_emotional_pulse",
                "analyze_attraction_dna",
                "analyze_conversion_funnel",
                "analyze_bonding_dynamics",
                "analyze_personal_evolution"
            ]
        if res == "insufficient_data":
            return "insufficient_data_message"
        if res == "error":
            return END
        return res

    workflow.add_conditional_edges(
        "validate_sufficiency",
        route_to_analyzers,
        [
            "analyze_emotional_pulse",
            "analyze_attraction_dna",
            "analyze_conversion_funnel",
            "analyze_bonding_dynamics",
            "analyze_personal_evolution",
            "insufficient_data_message",
            END
        ]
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
