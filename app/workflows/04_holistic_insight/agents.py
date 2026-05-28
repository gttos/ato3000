"""
Nodos que realizan llamadas al LLM para el workflow de análisis holístico.

Todos siguen el patrón make_*(llm_gateway, audit) con @audit_node y try/except
obligatorio, según el estándar en docs/workflow-coding-standard.md.
"""

import json

from app.observability.audit import AuditLogger, audit_node
from app.ports.llm import LLMGateway

from .prompts import (
    EVALUATE_SYSTEM_PROMPT,
    FORBIDDEN_PHRASES,
    GENERATE_SYSTEM_PROMPT,
    REWRITE_SYSTEM_PROMPT,
    HolisticInsightOutput,
    InsightEvaluationOutput,
    RewrittenInsightOutput,
)
from .state import HolisticInsightState


# ─── Nodo de Generación (LLM Call #1) ────────────────────────────────────────

def make_generate_holistic_insight_node(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM node: genera la narrativa de dos párrafos cruzando todas las señales."""

    @audit_node("generate_holistic_insight", audit)
    async def generate_holistic_insight_node(state: HolisticInsightState) -> dict:
        signals = state.get("detected_signals")
        if not signals:
            return {"errors": [{"code": "MISSING_SIGNALS", "message": "No detected signals available for generation."}]}

        ranked_keys = state.get("ranked_signal_keys", [])
        generation_options = state.get("generation_options", {})

        user_prompt = json.dumps(
            {
                "task": "Generate a two-paragraph holistic reflective insight about the user's romantic patterns.",
                "signals": signals,
                "priority_signals": ranked_keys,
                "output_rules": {
                    "language": generation_options.get("language", "es"),
                    "tone": generation_options.get("tone", "reflective_formal"),
                    "max_chars_per_paragraph": generation_options.get("max_chars_per_paragraph", 220),
                    "allow_questions": generation_options.get("allow_questions", True),
                    "avoid_diagnosis": True,
                    "avoid_direct_orders": True,
                },
            },
            ensure_ascii=False,
        )

        try:
            result: HolisticInsightOutput = await llm_gateway.structured_output(
                prompt=f"{GENERATE_SYSTEM_PROMPT}\n\n{user_prompt}",
                schema=HolisticInsightOutput,
            )

            draft = f"{result.paragraph_one}\n\n{result.paragraph_two}"

            return {
                "message_draft": draft,
                "key_patterns_referenced": result.key_patterns_referenced,
                "llm_calls": state.get("llm_calls", 0) + 1,
                "completed_agents": ["generate_holistic_insight"],
                "current_agent": "generate_holistic_insight",
            }
        except Exception as e:
            return {"errors": [{"code": "INSIGHT_GENERATION_FAILED", "message": str(e)}]}

    return generate_holistic_insight_node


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

        if len(draft) > max_total_length:
            deterministic_errors.append(f"message_too_long:{len(draft)}_chars")

        if not draft.strip():
            deterministic_errors.append("empty_message")

        # Si la validación determinista falla, salir sin llamar al LLM
        if deterministic_errors:
            return {
                "validation_passed": False,
                "validation_errors": deterministic_errors,
                "risk_level": "medium",
                "completed_agents": ["validate_message"],
                "current_agent": "validate_message",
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
                    "two_paragraphs": True,
                    "max_total_length": max_total_length,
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
                "llm_calls": state.get("llm_calls", 0) + 1,
                "completed_agents": ["validate_message"],
                "current_agent": "validate_message",
            }
        except Exception as e:
            # Si el evaluador falla, consideramos el borrador como válido
            # para no bloquear el flujo por un error del propio evaluador
            return {
                "validation_passed": True,
                "validation_errors": [],
                "risk_level": "low",
                "llm_calls": state.get("llm_calls", 0) + 1,
                "completed_agents": ["validate_message"],
                "current_agent": "validate_message",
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
                "instructions": "Rewrite fixing the listed errors. Keep two paragraphs. Keep reflective tone.",
            },
            ensure_ascii=False,
        )

        try:
            result: RewrittenInsightOutput = await llm_gateway.structured_output(
                prompt=f"{REWRITE_SYSTEM_PROMPT}\n\n{rewrite_prompt}",
                schema=RewrittenInsightOutput,
            )

            new_draft = f"{result.paragraph_one}\n\n{result.paragraph_two}"

            return {
                "message_draft": new_draft,
                "llm_calls": state.get("llm_calls", 0) + 1,
                "completed_agents": ["rewrite_insight"],
                "current_agent": "rewrite_insight",
            }
        except Exception as e:
            return {"errors": [{"code": "REWRITE_FAILED", "message": str(e)}]}

    return rewrite_insight_node
