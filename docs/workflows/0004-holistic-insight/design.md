# Holistic Insight (MDL) — Design

## Decisiones de Arquitectura

1. **Separación Determinista vs LLM**
   En lugar de enviarle el JSON gigante al LLM (lento, propenso a alucinaciones, gasta muchos tokens), usamos nodos deterministas para extraer señales semánticas estructuradas (`flirt_stagnation`, `recent_stagnation`). El LLM solo recibe las señales ya calculadas y se concentra en la narrativa.

2. **Loop de Validación (LLM as a Judge)**
   Implementamos un ciclo de validación de dos capas:
   - Capa 1: Validación determinista por regex / palabras prohibidas. Si falla, corta rápido.
   - Capa 2: Evaluación LLM. Verifica tono y ausencia de diagnósticos.
   Si alguna capa falla, el borrador pasa por un nodo de reescritura. Límite: 3 llamadas LLM.

3. **Fallback Seguro**
   Si todos los reintentos fallan, devolvemos un mensaje genérico seguro hardcodeado. Garantiza que el usuario nunca vea un error 500 y siempre reciba una respuesta.

## Diagrama del Grafo

```mermaid
graph TD
    START((START)) --> sanitize_input
    sanitize_input --> validate_sufficiency
    
    validate_sufficiency -- continue --> detect_patterns
    validate_sufficiency -- insufficient_data --> insufficient_data_message
    
    detect_patterns --> rank_signals
    rank_signals --> generate_holistic_insight
    generate_holistic_insight --> validate_message
    
    validate_message -- rewrite --> rewrite_insight
    rewrite_insight --> validate_message
    
    validate_message -- finalize --> finalize_insight
    validate_message -- fallback --> fallback_safe_message
    
    insufficient_data_message --> END((END))
    finalize_insight --> END
    fallback_safe_message --> END
```

## Estructura de Archivos

```
app/workflows/04_holistic_insight/
  __init__.py
  state.py
  nodes.py
  agents.py
  prompts.py
  graph.py
  README.md
```

## Estado (HolisticInsightState)

```python
class HolisticInsightState(BaseWorkflowState):
    raw_statistics: dict
    generation_options: dict
    safety_options: dict
    
    sanitized_data: dict | None
    has_sufficient_data: bool
    detected_signals: dict | None
    ranked_signal_keys: list[str] | None
    
    message_draft: str | None
    key_patterns_referenced: list[str]
    validation_errors: Annotated[list[str], operator.add]
    validation_passed: bool
    llm_calls: int
    
    final_insight: str | None
    risk_level: Literal["low", "medium", "high"]
```

## Referencias Técnicas
- [`docs/workflow-coding-standard.md`](../../workflow-coding-standard.md) — Para la implementación del loop de validación y `try/except`.
- [`app/workflows/03_supervisor_multiagent/`](../../../app/workflows/03_supervisor_multiagent/) — Workflow de referencia.
