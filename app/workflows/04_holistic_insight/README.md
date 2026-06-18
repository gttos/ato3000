# Flow 04: MDL Holistic Profile Insight Generator

Genera un análisis reflexivo de dos párrafos cruzando todas las estadísticas del perfil MDL del usuario. No es un insight por métrica, sino una narrativa integrada que relaciona patrones entre sí.

---

## Objetivo

Recibir el JSON completo del endpoint `/api/statistics/overview` de MDL y producir un texto reflexivo que ayude al usuario a observar sus patrones románticos sin diagnósticos ni consejos invasivos.

**Ejemplo de output esperado:**

> "En el período analizado aparecen señales que vale la pena mirar juntas. Tu win rate muestra una bajada importante, pero al mismo tiempo las experiencias que sí tuviste generaron una satisfacción levemente mayor que antes. Puede ser una señal de que estás siendo más selectivo sin darte cuenta. La mayoría de tus vínculos activos viven en una zona de flirt sin resolución clara, y el tiempo que pasás en esa etapa creció considerablemente.
>
> Sin actividad nueva en los últimos meses, puede ser un momento de pausa real, o de espera. El patrón geográfico sigue concentrado, y los signos predominantes en tu historial —Aries, Cáncer y Leo— comparten cierta intensidad emocional. Observar qué tipo de energía te genera más calma puede ser un punto de partida."

---

## Grafo

```
START
  ↓
sanitize_input              ← elimina PII, extrae solo lo necesario
  ↓
validate_sufficiency        ← mínimo 5 crushes en el historial
  ↓ [conditional]
  ├── insufficient_data → insufficient_data_message → END
  └── continue
        ↓
     (Fan-Out)
     ├── analyze_emotional_pulse     ← LLM node: analiza el pulso emocional
     ├── analyze_attraction_dna      ← LLM node: analiza rasgos de atracción y ADN
     ├── analyze_conversion_funnel   ← LLM node: analiza win rates y conversión
     ├── analyze_bonding_dynamics    ← LLM node: analiza compromisos y duraciones
     └── analyze_personal_evolution  ← LLM node: analiza cambios en el tiempo
        ↓ (Fan-In)
  synthesize_report         ← LLM node: genera la narrativa final
        ↓
  validate_message          ← determinista + LLM evaluador (si pasa el filtro)
        ↓ [conditional]
  ├── finalize → finalize_insight → END
  ├── rewrite  → rewrite_insight → validate_message (max 3 llamadas LLM total)
  └── fallback → fallback_safe_message → END
```

---

## Nodos

| Nodo | Archivo | Tipo | Descripción |
|---|---|---|---|
| `sanitize_input` | `nodes.py` | Determinista | Limpia el JSON, elimina PII |
| `validate_sufficiency` | `nodes.py` | Determinista | Verifica que hay >= 5 crushes |
| `analyze_emotional_pulse` | `agents.py` | LLM | Analiza la evolución de la satisfacción y perfiles emocionales |
| `analyze_attraction_dna` | `agents.py` | LLM | Analiza patrones de atracción, rasgos físicos y perfiles de insight |
| `analyze_conversion_funnel` | `agents.py` | LLM | Analiza el embudo de conversión, reveses y win rate |
| `analyze_bonding_dynamics` | `agents.py` | LLM | Analiza estabilidad, tipos de compromiso y velocidad de progresión |
| `analyze_personal_evolution` | `agents.py` | LLM | Analiza cambios estacionales, evolución de gustos y patrones a largo plazo |
| `synthesize_report` | `agents.py` | LLM | LLM: narrativa integrada |
| `validate_message` | `agents.py` | Determinista + LLM | Valida tono y seguridad |
| `rewrite_insight` | `agents.py` | LLM | Reescribe si hay errores |
| `finalize_insight` | `nodes.py` | Determinista | Promueve el draft como output final |
| `insufficient_data_message` | `nodes.py` | Determinista | Mensaje predefinido para pocos datos |
| `fallback_safe_message` | `nodes.py` | Determinista | Mensaje genérico si todos los reintentos fallan |

---

## Señales Detectadas

El nodo `detect_patterns` convierte el JSON en señales semánticas para el LLM:

- **`quality_vs_quantity_signal`**: `win_rate baja AND satisfacción sube` → patrón de selectividad
- **`flirt_stagnation`**: > 40% de crushes activos en FLIRT
- **`recent_stagnation`**: 0 nuevos crushes en los últimos 60 días
- **`win_rate_trend`**: dirección y fuerza del cambio
- **`missed_rate`**: % de crushes que terminan en MISSED (>20% = señal relevante)
- **`satisfaction_trend`**: dirección y fuerza del cambio en satisfacción
- **`flirt_duration_trend`**: si el tiempo promedio en FLIRT está subiendo
- **`commitment_distribution`**: tipo de compromiso dominante
- **`geographic_concentration`**: si > 40% de los crushes son de un solo país
- **`zodiac_pattern`**: signos más frecuentes (solo si cobertura >= 20%)

---

## Seguridad y Tono

### Frases prohibidas (validación determinista)
`tóxico`, `narcisista`, `manipulación`, `deberías dejar`, `tenés que`, `diagnóstico`, `trauma`, `dependencia emocional`, `apego ansioso`, `apego evitativo`, `te está usando`, `estás eligiendo mal`

### Tono objetivo
- Reflexivo y formal, no terapéutico
- Primera persona implícita ("aparece un patrón") no acusativa
- Preguntas abiertas permitidas
- Dos párrafos, ~180-220 caracteres cada uno

---

## Ejemplo de Payload (POST /workflow-runs)

```json
{
  "workflow_type": "holistic_insight",
  "input": {
    "raw_statistics": { ... },
    "generation_options": {
      "language": "es",
      "tone": "reflective_formal",
      "max_chars_per_paragraph": 220,
      "max_total_length": 500,
      "allow_questions": true
    },
    "safety_options": {
      "avoid_diagnosis": true,
      "avoid_direct_orders": true,
      "avoid_manipulation_advice": true,
      "avoid_sensitive_inference": true
    }
  }
}
```

Ver el ejemplo completo en `Ato3000_Postman_Collection.json` → item **"6. Flow 04 — Holistic Profile Insight"**.
