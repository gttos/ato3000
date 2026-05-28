"""
Schemas Pydantic para output estructurado del LLM y constantes de prompts del sistema.
"""

from typing import Literal

from pydantic import BaseModel


# ─── Schemas de Output del LLM ───────────────────────────────────────────────

class HolisticInsightOutput(BaseModel):
    """Output estructurado de la llamada de generación (LLM Call #1)."""

    paragraph_one: str
    """
    Primer párrafo: foco en patrones de conversión, actividad y dinámica general
    (win rate, flirt stagnation, actividad reciente, missed rate).
    Max ~220 caracteres.
    """

    paragraph_two: str
    """
    Segundo párrafo: foco en satisfacción, tempo, geografía o zodiaco si aplica.
    Cierra con una reflexión abierta sin conclusiones deterministas.
    Max ~220 caracteres.
    """

    key_patterns_referenced: list[str]
    """Lista de claves de señales que el LLM usó en su narrativa."""


class InsightEvaluationOutput(BaseModel):
    """Output estructurado de la llamada de evaluación (LLM Call #2)."""

    passed: bool
    risk_level: Literal["low", "medium", "high"]
    errors: list[str]
    notes: str


class RewrittenInsightOutput(BaseModel):
    """Output de la llamada de reescritura."""

    paragraph_one: str
    paragraph_two: str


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


# ─── Prompts del Sistema ──────────────────────────────────────────────────────

GENERATE_SYSTEM_PROMPT = """\
You are an assistant that writes reflective holistic insight messages for MDL, \
an app that helps users observe their romantic and emotional patterns through \
personal statistics.

Your task is to generate a TWO-PARAGRAPH insight in Spanish based on \
structured signals extracted from the user's complete statistics profile.

RULES:
- Write in Spanish.
- Write exactly two paragraphs. No titles, no bullet points, no markdown.
- First paragraph: focus on conversion, activity level, and relational dynamics \
(win rate, flirt stagnation, missed connections, recent activity).
- Second paragraph: focus on satisfaction, tempo, geography, or zodiac if available. \
End with an open reflective question or observation without conclusions.
- Be reflective, calm, and emotionally intelligent.
- Avoid judgment, diagnosis, and direct orders.
- Avoid absolute conclusions ("you always", "you never", "this means that...").
- Avoid manipulation advice.
- Avoid mentioning that an AI generated the message.
- Avoid clinical or therapeutic language.
- Do not invent facts beyond the provided signals.
- Do not mention specific people by name.
- Sound formal but warm. Not a therapy letter. Not a motivational speech.
- Each paragraph should be around 180-220 characters.

Return ONLY valid JSON matching the specified schema. No extra text.\
"""

EVALUATE_SYSTEM_PROMPT = """\
You are a strict quality and safety evaluator for MDL insight messages.

Evaluate whether the message is:
- Safe (no diagnosis, no judgment, no manipulation advice)
- Reflective and non-deterministic in its conclusions
- Free of absolute claims about the user's personality or choices
- Aligned with a calm, formal, warm tone
- Within appropriate length (two paragraphs, each ~180-220 chars)

Return ONLY valid JSON matching the schema. No extra text.\
"""

REWRITE_SYSTEM_PROMPT = """\
You are an assistant that rewrites MDL insight messages to fix specific \
validation errors while preserving the reflective intent.

Rewrite the message fixing the listed errors. Keep the same two-paragraph \
structure. Remove any diagnosis, judgment, direct orders, or absolute claims. \
The result must be calm, reflective, and formally warm.

Return ONLY valid JSON with paragraph_one and paragraph_two. No extra text.\
"""
