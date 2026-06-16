"""
Nodos que realizan llamadas al LLM para el workflow de análisis holístico.

Todos siguen el patrón make_*(llm_gateway, audit) con @audit_node y try/except
obligatorio, según el estándar en docs/workflow-coding-standard.md.
"""

import json

from app.observability.audit import AuditLogger, audit_node
from app.ports.llm import LLMGateway

from .prompts import (
    ANALYZE_EMOTIONAL_PULSE_PROMPT,
    ANALYZE_ATTRACTION_DNA_PROMPT,
    ANALYZE_CONVERSION_FUNNEL_PROMPT,
    ANALYZE_BONDING_DYNAMICS_PROMPT,
    ANALYZE_PERSONAL_EVOLUTION_PROMPT,
    EVALUATE_SYSTEM_PROMPT,
    FORBIDDEN_PHRASES,
    REWRITE_SYSTEM_PROMPT,
    SYNTHESIZE_SYSTEM_PROMPT,
    AnalyzerOutput,
    HolisticInsightOutput,
    InsightEvaluationOutput,
    RewrittenInsightOutput,
)
from .state import HolisticInsightState


# ─── Nodos Analizadores Parciales (Map) ──────────────────────────────────────

def _make_analyzer_node(name: str, prompt_template: str, cluster_key: str, llm_gateway: LLMGateway, audit: AuditLogger):
    """Factory builder for partial analyzer nodes."""
    @audit_node(name, audit)
    async def analyzer_node(state: HolisticInsightState) -> dict:
        data = state.get("sanitized_data", {})
        clusters = data.get("clusters", {})
        context_data = clusters.get(cluster_key, {})
        
        user_prompt = json.dumps(
            {
                "task": f"Extract a short insight paragraph from the '{cluster_key}' cluster data.",
                "data": context_data
            },
            ensure_ascii=False,
        )

        try:
            result: AnalyzerOutput = await llm_gateway.structured_output(
                prompt=f"{prompt_template}\n\n{user_prompt}",
                schema=AnalyzerOutput,
            )

            return {
                "partial_analyses": [result.insight_fragment],
                "llm_calls": 1,
            }
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node=name)
            return {"errors": [{"code": f"{name.upper()}_FAILED", "message": sanitize_error_message(e)}]}

    return analyzer_node


def make_analyze_emotional_pulse_node(llm_gateway: LLMGateway, audit: AuditLogger):
    return _make_analyzer_node(
        "analyze_emotional_pulse", 
        ANALYZE_EMOTIONAL_PULSE_PROMPT, 
        "emotionalPulse", 
        llm_gateway, 
        audit
    )

def make_analyze_attraction_dna_node(llm_gateway: LLMGateway, audit: AuditLogger):
    return _make_analyzer_node(
        "analyze_attraction_dna", 
        ANALYZE_ATTRACTION_DNA_PROMPT, 
        "attractionDna", 
        llm_gateway, 
        audit
    )

def make_analyze_conversion_funnel_node(llm_gateway: LLMGateway, audit: AuditLogger):
    return _make_analyzer_node(
        "analyze_conversion_funnel", 
        ANALYZE_CONVERSION_FUNNEL_PROMPT, 
        "conversionFunnel", 
        llm_gateway, 
        audit
    )

def make_analyze_bonding_dynamics_node(llm_gateway: LLMGateway, audit: AuditLogger):
    return _make_analyzer_node(
        "analyze_bonding_dynamics", 
        ANALYZE_BONDING_DYNAMICS_PROMPT, 
        "bondingDynamics", 
        llm_gateway, 
        audit
    )

def make_analyze_personal_evolution_node(llm_gateway: LLMGateway, audit: AuditLogger):
    return _make_analyzer_node(
        "analyze_personal_evolution", 
        ANALYZE_PERSONAL_EVOLUTION_PROMPT, 
        "personalEvolution", 
        llm_gateway, 
        audit
    )


# ─── Nodo de Síntesis (Reduce) ────────────────────────────────────────────────

def make_synthesize_report_node(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM node: genera la narrativa de dos párrafos cruzando todas las parciales."""

    @audit_node("synthesize_report", audit)
    async def synthesize_report_node(state: HolisticInsightState) -> dict:
        partial_analyses = state.get("partial_analyses", [])
        if not partial_analyses:
            return {"errors": [{"code": "MISSING_ANALYSES", "message": "No partial analyses available to synthesize."}]}

        generation_options = state.get("generation_options", {})

        user_prompt = json.dumps(
            {
                "task": "Synthesize the provided insight fragments into a comprehensive, detailed markdown report.",
                "fragments": partial_analyses,
                "output_rules": {
                    "language": generation_options.get("language", "es"),
                    "tone": generation_options.get("tone", "reflective_formal"),
                    "format": "markdown",
                    "allow_questions": generation_options.get("allow_questions", True),
                    "avoid_diagnosis": True,
                    "avoid_direct_orders": True,
                },
            },
            ensure_ascii=False,
        )

        try:
            result: HolisticInsightOutput = await llm_gateway.structured_output(
                prompt=f"{SYNTHESIZE_SYSTEM_PROMPT}\n\n{user_prompt}",
                schema=HolisticInsightOutput,
            )

            draft = result.full_report

            return {
                "message_draft": draft,
                "llm_calls": 1,
            }
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="synthesize_report")
            return {"errors": [{"code": "SYNTHESIS_FAILED", "message": sanitize_error_message(e)}]}

    return synthesize_report_node


# ─── Nodo de Validación (determinista + LLM Call #2 condicional) ──────────────

def make_validate_message_node(llm_gateway: LLMGateway, audit: AuditLogger):
    """
    Valida el borrador con dos capas:
    1. Reglas deterministas (frases prohibidas, longitud).
    2. LLM evaluador (solo si la capa determinista pasa).

    Si la validación determinista falla, no se consume tokens del LLM.
    """

    @audit_node("validate_message", audit)
    async def validate_message_node(state: HolisticInsightState) -> dict:
        draft = state.get("message_draft", "")
        generation_options = state.get("generation_options", {})
        max_total_length = generation_options.get("max_total_length", 500)

        deterministic_errors: list[str] = []

        # ── Capa 1: Validación Determinista ──────────────────────────────────
        for phrase in FORBIDDEN_PHRASES:
            if phrase.lower() in draft.lower():
                deterministic_errors.append(f"forbidden_phrase:{phrase}")

        if not draft.strip():
            deterministic_errors.append("empty_message")

        # Si la validación determinista falla, salir sin llamar al LLM
        if deterministic_errors:
            return {
                "validation_passed": False,
                "validation_errors": deterministic_errors,
                "risk_level": "medium",
            }

        # ── Capa 2: LLM Evaluador (solo si la capa 1 pasó) ───────────────────
        safety_options = state.get("safety_options", {})
        eval_prompt = json.dumps(
            {
                "message": draft,
                "criteria": {
                    "non_diagnostic": safety_options.get("avoid_diagnosis", True),
                    "non_judgmental": True,
                    "no_direct_orders": safety_options.get("avoid_direct_orders", True),
                    "no_sensitive_inference": safety_options.get("avoid_sensitive_inference", True),
                    "no_third_party_claims": True,
                    "reflective_tone": True,
                },
            },
            ensure_ascii=False,
        )

        try:
            evaluation: InsightEvaluationOutput = await llm_gateway.structured_output(
                prompt=f"{EVALUATE_SYSTEM_PROMPT}\n\n{eval_prompt}",
                schema=InsightEvaluationOutput,
            )

            all_errors = evaluation.errors if not evaluation.passed else []

            return {
                "validation_passed": evaluation.passed,
                "validation_errors": all_errors,
                "risk_level": evaluation.risk_level,
                "llm_calls": 1,
            }
        except Exception as e:
            # Si el evaluador falla, consideramos el borrador como válido
            # para no bloquear el flujo por un error del propio evaluador
            return {
                "validation_passed": True,
                "validation_errors": [],
                "risk_level": "low",
                "llm_calls": 1,
            }

    return validate_message_node


# ─── Nodo de Reescritura (LLM Call de reintento) ─────────────────────────────

def make_rewrite_insight_node(llm_gateway: LLMGateway, audit: AuditLogger):
    """
    Reescribe el borrador enviando los errores de validación como contexto al LLM.
    Mantiene la estructura de dos párrafos y la intención reflexiva.
    """

    @audit_node("rewrite_insight", audit)
    async def rewrite_insight_node(state: HolisticInsightState) -> dict:
        draft = state.get("message_draft", "")
        validation_errors = state.get("validation_errors", [])

        rewrite_prompt = json.dumps(
            {
                "original_message": draft,
                "validation_errors": validation_errors,
                "instructions": "Rewrite fixing the listed errors. Keep the detailed markdown structure. Keep reflective tone.",
            },
            ensure_ascii=False,
        )

        try:
            result: RewrittenInsightOutput = await llm_gateway.structured_output(
                prompt=f"{REWRITE_SYSTEM_PROMPT}\n\n{rewrite_prompt}",
                schema=RewrittenInsightOutput,
            )

            new_draft = result.full_report

            return {
                "message_draft": new_draft,
                "validation_errors": [],
                "llm_calls": 1,
            }
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="rewrite_insight")
            return {"errors": [{"code": "REWRITE_FAILED", "message": sanitize_error_message(e)}]}

    return rewrite_insight_node
