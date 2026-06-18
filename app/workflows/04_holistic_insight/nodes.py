"""
Nodos deterministas y funciones de enrutamiento para el workflow holístico.

Ninguna función aquí llama al LLM. Su responsabilidad es:
1. Sanear el JSON de entrada.
2. Validar que hay datos suficientes.
3. Dirigir el flujo según el resultado de validaciones.
"""

from typing import Any

from .state import HolisticInsightState

# ─── Constantes ──────────────────────────────────────────────────────────────

# Claves de contexto que nunca deben llegar al LLM
_FORBIDDEN_KEYS = {"crush_name", "phone", "instagram", "whatsapp", "photo_url", "email"}

# ─── Nodo 1: Saneamiento de Input ────────────────────────────────────────────

async def sanitize_input_node(state: HolisticInsightState) -> dict:
    """
    Extrae solo los campos necesarios del JSON de entrada y elimina
    cualquier clave que contenga datos personales identificables.
    """
    raw = state.get("raw_statistics", {})
    data = raw.get("data", raw)  # soporta el JSON con o sin wrapper "data"

    def _strip_pii(obj: Any) -> Any:
        """Elimina recursivamente claves prohibidas de cualquier dict."""
        if isinstance(obj, dict):
            return {
                k: _strip_pii(v)
                for k, v in obj.items()
                if k not in _FORBIDDEN_KEYS
            }
        if isinstance(obj, list):
            return [_strip_pii(item) for item in obj]
        return obj

    sanitized = _strip_pii(data)

    return {"sanitized_data": sanitized}


# ─── Nodo 2: Validación de Suficiencia ───────────────────────────────────────

async def validate_sufficiency_node(state: HolisticInsightState) -> dict:
    """
    Verifica que el dataset tiene suficientes datos para un análisis
    significativo. Umbral mínimo: 5 crushes en el historial total.
    """
    data = state.get("sanitized_data", {})
    meta = data.get("meta", {})
    total_crushes = meta.get("totalCrushes", 0)

    has_sufficient = total_crushes >= 5

    return {"has_sufficient_data": has_sufficient}


# ─── Nodo Terminal: Datos Insuficientes ──────────────────────────────────────

async def insufficient_data_message_node(state: HolisticInsightState) -> dict:
    """Retorna un mensaje predefinido cuando no hay datos suficientes para analizar."""
    return {
        "final_insight": (
            "Todavía no hay suficientes datos para generar un análisis de tus patrones. "
            "A medida que registres más crushes y experiencias, MDL podrá ayudarte a "
            "observar tendencias con más claridad y profundidad."
        ),
        "risk_level": "low",
        "validation_passed": True,
    }


# ─── Nodo Terminal: Finalización ─────────────────────────────────────────────

async def finalize_insight_node(state: HolisticInsightState) -> dict:
    """Promueve el borrador validado como insight final."""
    return {"final_insight": state.get("message_draft")}


# ─── Nodo Terminal: Fallback Seguro ──────────────────────────────────────────

async def fallback_safe_message_node(state: HolisticInsightState) -> dict:
    """
    Mensaje genérico seguro para cuando todos los reintentos de validación fallan.
    No contiene afirmaciones sobre el usuario, solo una invitación a la observación.
    """
    return {
        "final_insight": (
            "Tus estadísticas muestran un recorrido con diferentes etapas y ritmos. "
            "Cada patrón que aparece puede ser una oportunidad para observar qué tipo "
            "de vínculos te generan más satisfacción y qué dinámicas se repiten.\n\n"
            "Mirar estos datos sin prisa y sin conclusiones rápidas puede ser una forma "
            "de entender mejor qué estás buscando realmente en tus conexiones."
        ),
        "risk_level": "low",
        "validation_passed": True,
    }


# ─── Funciones de Enrutamiento ───────────────────────────────────────────────

def route_after_sufficiency(state: HolisticInsightState) -> str:
    """Decide si continuar con el análisis o emitir el mensaje de datos insuficientes."""
    if state.get("errors"):
        return "error"
    if not state.get("has_sufficient_data"):
        return "insufficient_data"
    return "continue"


def route_after_validation(state: HolisticInsightState) -> str:
    """
    Decide si finalizar, reescribir o usar el fallback seguro.
    El fallback se activa cuando se alcanza el límite de reintentos (3 llamadas LLM de reintento, total >= 11).
    """
    if state.get("errors"):
        return "error"
    if state.get("validation_passed"):
        return "finalize"
    if state.get("llm_calls", 0) >= 11:
        return "fallback"
    return "rewrite"
