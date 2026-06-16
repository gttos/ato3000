# Holistic Insight V2 (MDL) — Design

## Decisiones de Arquitectura

1. **Patrón Map-Reduce / Fan-Out Fan-In**
   En lugar de un análisis lineal, dividimos la carga cognitiva del LLM en 5 nodos paralelos. Cada nodo se encarga de analizar un vector específico del comportamiento romántico del usuario. Esto reduce alucinaciones, baja el consumo de tokens de entrada/salida y paraleliza la latencia de la inferencia.

2. **Nodos Analizadores (Map)**
   Los cinco nodos LLM en paralelo son:
   - `analyze_emotional_pulse`: Se enfoca en la evolución de la satisfacción, breakdowns emocionales y momentum.
   - `analyze_attraction_dna`: Se enfoca en perfiles de ratings y de insight, rasgos y géneros.
   - `analyze_conversion_funnel`: Se enfoca en win rates, reveses y conversiones.
   - `analyze_bonding_dynamics`: Se enfoca en estabilidad de vínculos y niveles de compromiso.
   - `analyze_personal_evolution`: Se enfoca en la evolución a largo plazo de gustos y patrones temporales.

3. **Nodo Sintetizador (Reduce)**
   El nodo `synthesize_report` recibe los cinco análisis parciales (usando `Annotated[list[str], operator.add]` en el estado) y los funde en un solo reporte coherente y empático.

4. **Loop de Validación (LLM as a Judge)**
   Mantenemos el ciclo de validación de dos capas (determinista + LLM) sobre el reporte final sintetizado, para asegurar tono seguro y no clínico.

## Diagrama del Grafo

```mermaid
graph TD
    START((START)) --> sanitize_input
    sanitize_input --> validate_sufficiency
    
    validate_sufficiency -- continue --> analyze_emotional_pulse
    validate_sufficiency -- continue --> analyze_attraction_dna
    validate_sufficiency -- continue --> analyze_conversion_funnel
    validate_sufficiency -- continue --> analyze_bonding_dynamics
    validate_sufficiency -- continue --> analyze_personal_evolution
    
    validate_sufficiency -- insufficient_data --> insufficient_data_message
    
    analyze_emotional_pulse --> synthesize_report
    analyze_attraction_dna --> synthesize_report
    analyze_conversion_funnel --> synthesize_report
    analyze_bonding_dynamics --> synthesize_report
    analyze_personal_evolution --> synthesize_report
    
    synthesize_report --> validate_message
    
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
  state.py         # HolisticInsightState con partial_analyses
  nodes.py         # Nodos deterministas y routing
  agents.py        # 4 analizadores + 1 sintetizador + validador/reescritor
  prompts.py       # Prompts por dimensión
  graph.py         # Conexiones paralelas (Fan-out)
  README.md
```
