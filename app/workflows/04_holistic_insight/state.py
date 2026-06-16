import operator
from typing import Annotated, Any, Literal

from app.workflows.shared.base_state import BaseWorkflowState


class HolisticInsightState(BaseWorkflowState):
    """
    Estado del workflow de análisis holístico de perfil MDL.

    El flujo recibe el JSON completo del overview de estadísticas,
    extrae señales estructuradas de forma determinista, y genera
    una narrativa de dos párrafos que cruza todos los patrones.
    """

    # ─── Input desde MDL ────────────────────────────────────────────────────
    raw_statistics: dict[str, Any]  # El JSON completo de /api/statistics/ai-payload

    # Opciones de generación enviadas por el cliente
    generation_options: dict[str, Any]  # language, tone, max_length, allow_questions
    safety_options: dict[str, Any]      # avoid_diagnosis, avoid_direct_orders, etc.

    # ─── Procesamiento intermedio (nodos deterministas) ──────────────────────
    sanitized_data: dict[str, Any] | None        # JSON limpio: solo lo que el LLM necesita
    has_sufficient_data: bool                    # False si hay < 5 crushes totales

    # Resultados de los analizadores paralelos (Fan-Out/Fan-In)
    partial_analyses: Annotated[list[str], operator.add]

    # ─── Generación y validación ─────────────────────────────────────────────
    message_draft: str | None                    # borrador del LLM (dos párrafos)
    key_patterns_referenced: list[str]           # qué patrones citó el LLM en el draft

    validation_errors: Annotated[list[str], operator.add]  # acumula errores entre reintentos
    validation_passed: bool
    llm_calls: Annotated[int, operator.add]      # contador para limitar el loop de reintentos

    # ─── Output final ────────────────────────────────────────────────────────
    final_insight: str | None                    # el texto final (dos párrafos) listo para persitir
    risk_level: Literal["low", "medium", "high"]
