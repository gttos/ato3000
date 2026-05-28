"""
Nodos deterministas y funciones de enrutamiento para el workflow holístico.

Ninguna función aquí llama al LLM. Su responsabilidad es:
1. Sanear el JSON de entrada.
2. Validar que hay datos suficientes.
3. Extraer señales estructuradas del dataset completo.
4. Priorizar esas señales por relevancia.
5. Dirigir el flujo según el resultado de validaciones.
"""

from typing import Any

from .state import HolisticInsightState

# ─── Constantes ──────────────────────────────────────────────────────────────

# Claves de contexto que nunca deben llegar al LLM
_FORBIDDEN_KEYS = {"crush_name", "phone", "instagram", "whatsapp", "photo_url", "email"}

# Señales ordenadas por prioridad (las primeras son más impactantes para la narrativa)
_SIGNAL_PRIORITY = [
    "quality_vs_quantity",
    "flirt_stagnation",
    "recent_stagnation",
    "win_rate_trend",
    "missed_rate",
    "satisfaction_trend",
    "flirt_duration_trend",
    "commitment_distribution",
    "geographic_concentration",
    "zodiac_pattern",
]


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
    history = data.get("history", {})
    total_crushes = history.get("totalCrushes", 0)

    has_sufficient = total_crushes >= 5

    return {"has_sufficient_data": has_sufficient}


# ─── Nodo 3: Detección de Patrones ───────────────────────────────────────────

async def detect_patterns_node(state: HolisticInsightState) -> dict:
    """
    Convierte el JSON de estadísticas en señales estructuradas y semánticas.

    Este nodo es el corazón determinista del sistema: transforma números crudos
    en conceptos que el LLM puede interpretar con precisión, sin que tenga que
    "leer" el JSON directamente. Esto reduce tokens y mejora la calidad del output.
    """
    data = state.get("sanitized_data", {})

    signals: dict[str, Any] = {}

    # ── Historial general ────────────────────────────────────────────────────
    history = data.get("history", {})
    total_crushes = history.get("totalCrushes", 0)
    total_experiences = history.get("totalExperiences", 0)
    total_relationships = history.get("totalRelationships", 0)

    signals["meta"] = {
        "total_crushes": total_crushes,
        "total_experiences": total_experiences,
        "total_relationships": total_relationships,
    }

    # ── Actividad reciente ────────────────────────────────────────────────────
    activity_data = data.get("activity", {})
    if activity_data.get("status") == "available":
        windows = activity_data.get("value", {}).get("windows", [])
        crush_trend = activity_data.get("value", {}).get("crushTrend", "stable")

        # Calcular actividad en ventanas de 30 y 60 días
        window_30 = next((w for w in windows if w.get("windowDays") == 30), {})
        window_60 = next((w for w in windows if w.get("windowDays") == 60), {})
        window_90 = next((w for w in windows if w.get("windowDays") == 90), {})

        recent_stagnation = (
            window_30.get("newCrushes", 0) == 0
            and window_60.get("newCrushes", 0) == 0
        )

        if window_90.get("newCrushes", 0) == 0:
            activity_level = "very_low"
        elif window_60.get("newCrushes", 0) == 0:
            activity_level = "low"
        elif window_30.get("newCrushes", 0) == 0:
            activity_level = "moderate"
        else:
            activity_level = "active"

        signals["activity"] = {
            "level": activity_level,
            "recent_stagnation": recent_stagnation,
            "trend": crush_trend,
            "last_90_days_crushes": window_90.get("newCrushes", 0),
            "last_90_days_experiences": window_90.get("newExperiences", 0),
        }

    # ── Estado actual de crushes ──────────────────────────────────────────────
    current_state_list = data.get("currentState", [])
    state_map = {s["stateCode"]: s["count"] for s in current_state_list}

    flirt_count = state_map.get("FLIRT", 0)
    missed_count = state_map.get("MISSED", 0)
    relationship_count = state_map.get("RELATIONSHIP", 0)

    flirt_ratio = round(flirt_count / total_crushes, 2) if total_crushes > 0 else 0
    missed_rate = round(missed_count / total_crushes, 2) if total_crushes > 0 else 0

    signals["current_state"] = {
        "flirt_stagnation_ratio": flirt_ratio,
        "flirt_stagnation": flirt_ratio > 0.40,
        "missed_rate": missed_rate,
        "high_missed_rate": missed_rate > 0.20,
        "relationship_count": relationship_count,
        "relationship_rate": round(relationship_count / total_crushes * 100, 1) if total_crushes > 0 else 0,
    }

    # ── Conversión y Win Rate ─────────────────────────────────────────────────
    summary_cards = data.get("summaryCards", {})
    conversion_data = data.get("conversion", {})

    win_rate_card = summary_cards.get("winRate", {})
    win_rate_comparison = win_rate_card.get("comparison", {})
    win_rate_confidence = win_rate_card.get("confidence", {})

    rejection_rate_value = conversion_data.get("rejectionRate", {}).get("value")
    rejection_level = "low"
    if rejection_rate_value is not None:
        if rejection_rate_value > 25:
            rejection_level = "high"
        elif rejection_rate_value > 10:
            rejection_level = "moderate"

    signals["conversion"] = {
        "win_rate_value": win_rate_card.get("value"),
        "win_rate_trend": win_rate_comparison.get("trendDirection"),
        "win_rate_change_strength": win_rate_comparison.get("changeStrength"),
        "win_rate_confidence": win_rate_confidence.get("level"),
        "rejection_rate": rejection_rate_value,
        "rejection_level": rejection_level,
    }

    # ── Satisfacción ──────────────────────────────────────────────────────────
    satisfaction_data = data.get("satisfaction", {})
    if satisfaction_data.get("status") == "available":
        sat_value = satisfaction_data.get("value", {}).get("average")
        sat_comparison = satisfaction_data.get("comparison", {})
        current_vs_past = satisfaction_data.get("value", {}).get("currentVsPast", {})

        if sat_value is not None:
            if sat_value < 4:
                sat_level = "low"
            elif sat_value < 7:
                sat_level = "moderate"
            else:
                sat_level = "high"
        else:
            sat_level = "unknown"

        signals["satisfaction"] = {
            "average": sat_value,
            "level": sat_level,
            "trend": sat_comparison.get("trendDirection"),
            "change_strength": sat_comparison.get("changeStrength"),
            "current_period": current_vs_past.get("currentPeriodAverageSatisfaction"),
            "past_period": current_vs_past.get("pastPeriodAverageSatisfaction"),
            "difference": current_vs_past.get("difference"),
        }

    # ── Señal integradora: Calidad vs Cantidad ────────────────────────────────
    win_trend = signals.get("conversion", {}).get("win_rate_trend")
    sat_trend = signals.get("satisfaction", {}).get("trend")
    quality_vs_quantity = (
        win_trend == "down" and sat_trend == "up"
    )
    signals["quality_vs_quantity_signal"] = quality_vs_quantity

    # ── Tiempo / Tempo ────────────────────────────────────────────────────────
    time_data = data.get("time", {})
    avg_flirt = time_data.get("averageTimeInFlirt", {})
    time_to_win = time_data.get("timeToWin", {})

    if avg_flirt.get("status") == "available":
        flirt_dur_comparison = avg_flirt.get("comparison", {})
        signals["tempo"] = {
            "avg_time_in_flirt_days": avg_flirt.get("value"),
            "flirt_duration_trend": flirt_dur_comparison.get("trendDirection"),
            "flirt_duration_change_strength": flirt_dur_comparison.get("changeStrength"),
            "avg_time_to_win_days": time_to_win.get("value") if time_to_win.get("status") == "available" else None,
        }

    # ── Distribución de compromiso ────────────────────────────────────────────
    commitment_data = data.get("commitmentLevel", {})
    if commitment_data.get("status") == "available":
        commitment_list = commitment_data.get("value", [])
        if commitment_list:
            dominant = max(commitment_list, key=lambda x: x.get("count", 0))
            signals["commitment"] = {
                "dominant_type": dominant.get("slug"),
                "dominant_percentage": dominant.get("percentage"),
                "distribution": [
                    {"type": c.get("slug"), "percentage": c.get("percentage")}
                    for c in commitment_list
                ],
            }

    # ── Geografía ────────────────────────────────────────────────────────────
    countries_data = data.get("topCountries", {})
    if countries_data.get("status") == "available":
        nationalities = countries_data.get("value", {}).get("nationalityBreakdown", [])
        if nationalities:
            top = nationalities[0]
            geographic_concentration = "concentrated" if top.get("percentage", 0) > 40 else "diverse"
            signals["geography"] = {
                "top_country": top.get("name"),
                "top_country_percentage": top.get("percentage"),
                "concentration": geographic_concentration,
                "top_5": [
                    {"country": n.get("name"), "percentage": n.get("percentage")}
                    for n in nationalities[:5]
                ],
            }

    # ── Zodiaco ───────────────────────────────────────────────────────────────
    zodiac_data = data.get("zodiac", {})
    if zodiac_data.get("status") == "available":
        zodiac_list = zodiac_data.get("value", {}).get("zodiacId", [])
        zodiac_confidence = zodiac_data.get("confidence", {})
        if zodiac_list and zodiac_confidence.get("coveragePercentage", 0) >= 20:
            # Solo incluimos el zodiaco si tiene al menos 20% de cobertura
            top_signs = zodiac_list[:3]
            signals["zodiac"] = {
                "top_signs": [{"id": z.get("id"), "percentage": z.get("percentage")} for z in top_signs],
                "coverage_percentage": zodiac_confidence.get("coveragePercentage"),
                "confidence": zodiac_confidence.get("level"),
            }

    return {"detected_signals": signals}


# ─── Nodo 4: Ranking de Señales ──────────────────────────────────────────────

async def rank_signals_node(state: HolisticInsightState) -> dict:
    """
    Prioriza las señales detectadas para que el LLM las reciba en orden
    de relevancia. Las señales con alta confianza y mayor cambio van primero.
    """
    signals = state.get("detected_signals", {})

    active_signal_keys = []

    # Señal integradora primero (la más poderosa para la narrativa)
    if signals.get("quality_vs_quantity_signal"):
        active_signal_keys.append("quality_vs_quantity")

    # Señales de conversión y conversión
    if signals.get("current_state", {}).get("flirt_stagnation"):
        active_signal_keys.append("flirt_stagnation")

    if signals.get("activity", {}).get("recent_stagnation"):
        active_signal_keys.append("recent_stagnation")

    win_rate_strength = signals.get("conversion", {}).get("win_rate_change_strength")
    if win_rate_strength in ("strong", "moderate"):
        active_signal_keys.append("win_rate_trend")

    if signals.get("current_state", {}).get("high_missed_rate"):
        active_signal_keys.append("missed_rate")

    # Satisfacción
    if signals.get("satisfaction", {}).get("trend"):
        active_signal_keys.append("satisfaction_trend")

    # Tempo
    flirt_dur_trend = signals.get("tempo", {}).get("flirt_duration_trend")
    if flirt_dur_trend:
        active_signal_keys.append("flirt_duration_trend")

    # Distribución de compromiso
    if signals.get("commitment"):
        active_signal_keys.append("commitment_distribution")

    # Geografía y zodiaco (datos de contexto, menos prioritarios)
    if signals.get("geography"):
        active_signal_keys.append("geographic_concentration")

    if signals.get("zodiac"):
        active_signal_keys.append("zodiac_pattern")

    return {"ranked_signal_keys": active_signal_keys}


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
    El fallback se activa cuando se alcanza el límite de reintentos (3 llamadas LLM).
    """
    if state.get("errors"):
        return "error"
    if state.get("validation_passed"):
        return "finalize"
    if state.get("llm_calls", 0) >= 3:
        return "fallback"
    return "rewrite"
