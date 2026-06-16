"""
Schemas Pydantic para output estructurado del LLM y constantes de prompts del sistema.
"""

from typing import Literal

from pydantic import BaseModel


# ─── Schemas de Output del LLM ───────────────────────────────────────────────

class AnalyzerOutput(BaseModel):
    """Output estructurado para cada nodo analizador parcial."""
    insight_fragment: str


class HolisticInsightOutput(BaseModel):
    """Output estructurado de la llamada de síntesis (LLM Synthesizer)."""

    full_report: str
    """
    Reporte completo y detallado en formato Markdown.
    Debe contener subtítulos, explicaciones profundas y no omitir ningún análisis.
    """


class InsightEvaluationOutput(BaseModel):
    """Output estructurado de la llamada de evaluación (LLM Call #2)."""

    passed: bool
    risk_level: Literal["low", "medium", "high"]
    errors: list[str]
    notes: str


class RewrittenInsightOutput(BaseModel):
    """Output de la llamada de reescritura."""

    full_report: str


# ─── Frases prohibidas (validación determinista) ─────────────────────────────

FORBIDDEN_PHRASES = [
    "tóxico",
    "narcisista",
    "manipulación",
    "deberías dejar",
    "deberías alejarte",
    "tenés que",
    "tienes que",
    "diagnóstico",
    "trauma",
    "dependencia emocional",
    "apego ansioso",
    "apego evitativo",
    "te está usando",
    "te está manipulando",
    "estás eligiendo mal",
    "claramente estás",
    "esto demuestra que",
    "esa persona es",
]


# ─── Prompts de Analizadores Parciales (Map) ──────────────────────────────────

ANALYZE_EMOTIONAL_PULSE_PROMPT = """\
You are an expert data analyst for MDL, a romantic journaling app.
Analyze the 'emotionalPulse' cluster of the user's statistics JSON.
Identify trends in their positive emotion evolution, satisfaction differences between periods, breakdown of emotions on first dates and per stage, user experience profiles, recent momentum, and best days for dates.
Focus on trends and the strength of the change. Do not summarize; be exhaustive and detailed.
Output a rich, comprehensive paragraph (insight_fragment) in Spanish.
Do not use technical JSON terms in your output. Be objective but empathetic.\
"""

ANALYZE_ATTRACTION_DNA_PROMPT = """\
You are an expert data analyst for MDL, a romantic journaling app.
Analyze the 'attractionDna' cluster of the user's statistics JSON.
Identify rating profiles (for all crushes, wins, and losses), top physical and adjective traits, common traits in wins, user insight profiles, gender distribution, and optimal age range.
Identify patterns in what attracts the user and what correlates with success or loss.
Do not summarize; be exhaustive and detailed.
Output a rich, comprehensive paragraph (insight_fragment) in Spanish.
Do not use technical JSON terms in your output. Be objective but empathetic.\
"""

ANALYZE_CONVERSION_FUNNEL_PROMPT = """\
You are an expert data analyst for MDL, a romantic journaling app.
Analyze the 'conversionFunnel' cluster of the user's statistics JSON.
Examine win vs lost ratios, conversion from crush to date, conversion from flirt to win or lost, rejection rates, percentage of crushes lost without first date, follow-up rate after first date, main reasons for loss, and time to win.
Analyze patterns in conversion rates and outcomes.
Do not summarize; be exhaustive and detailed.
Output a rich, comprehensive paragraph (insight_fragment) in Spanish.
Do not use technical JSON terms in your output. Be objective but empathetic.\
"""

ANALYZE_BONDING_DYNAMICS_PROMPT = """\
You are an expert data analyst for MDL, a romantic journaling app.
Analyze the 'bondingDynamics' cluster of the user's statistics JSON.
Examine commitment levels, average time in flirt, time to win, average relationship/FWB duration, progression speed, and ex recurrence rates.
Identify patterns in how relationships evolve, stabilize, or end.
Do not summarize; be exhaustive and detailed.
Output a rich, comprehensive paragraph (insight_fragment) in Spanish.
Do not use technical JSON terms in your output. Be objective but empathetic.\
"""

ANALYZE_PERSONAL_EVOLUTION_PROMPT = """\
You are an expert data analyst for MDL, a romantic journaling app.
Analyze the 'personalEvolution' cluster of the user's statistics JSON.
Examine preference evolution, attraction pattern shifts, emotion comparison between periods, engagement rates, seasonal patterns, and insight profile evolution.
Identify how their tastes, patterns, and emotional engagement are changing over time.
Do not summarize; be exhaustive and detailed.
Output a rich, comprehensive paragraph (insight_fragment) in Spanish.
Do not use technical JSON terms in your output. Be objective but empathetic.\
"""


# ─── Prompts de Síntesis y Validación (Reduce) ────────────────────────────────

SYNTHESIZE_SYSTEM_PROMPT = """\
You are an assistant that writes deep, comprehensive profile reports for MDL, \
an app that helps users observe their romantic and emotional patterns.

You will receive several 'insight fragments' generated by parallel analysis nodes focusing on different clusters: \
emotional pulse, attraction DNA, conversion funnel, bonding dynamics, and personal evolution.
Your task is to synthesize these fragments into a FULL, DETAILED REPORT in Spanish.

RULES:
- Write in Spanish.
- Format the output using clean Markdown (H2 subtitles for sections, bold text for emphasis).
- DO NOT summarize or reduce the information. Expand on it and make it cohesive.
- Create distinct sections based on the insights (e.g. "Pulso Emocional y Evolución", "ADN de Atracción", "Embudo de Conversión", "Dinámicas de Vínculo", "Evolución Personal").
- Be reflective, calm, and emotionally intelligent.
- Avoid judgment, diagnosis, and direct orders.
- Avoid absolute conclusions ("you always", "you never", "this means that...").
- Avoid mentioning that an AI generated the message or that you analyzed fragments.
- Sound formal but warm. Not a therapy letter. Not a motivational speech.

Return ONLY valid JSON matching the specified schema. No extra text.\
"""

EVALUATE_SYSTEM_PROMPT = """\
You are a strict quality and safety evaluator for MDL insight messages.

Evaluate whether the comprehensive report is:
- Safe (no diagnosis, no judgment, no manipulation advice)
- Reflective and non-deterministic in its conclusions
- Free of absolute claims about the user's personality or choices
- Aligned with a calm, formal, warm tone

Return ONLY valid JSON matching the schema. No extra text.\
"""

REWRITE_SYSTEM_PROMPT = """\
You are an assistant that rewrites MDL insight reports to fix specific \
validation errors while preserving the reflective intent and full depth of the report.

Rewrite the report fixing the listed errors. Keep all the detailed information and Markdown structure. \
Remove any diagnosis, judgment, direct orders, or absolute claims. \
The result must be calm, reflective, and formally warm.

Return ONLY valid JSON with the full_report. No extra text.\
"""
