# Holistic Insight (MDL) — Tasks

## Estado General
✅ Completado

---

## Fase 1: Implementación del Grafo
**Estado:** [x] Completado y verificado

**Prompt para el agente:**
```
Vas a implementar el Workflow 04 (`holistic_insight`) que analiza perfiles románticos basándose en el JSON de estadísticas de MDL.

Antes de escribir código:
1. Lee `README.md` para entender la arquitectura.
2. Lee `docs/workflow-coding-standard.md` (¡Obligatorio!).
3. Revisa `docs/features/holistic-insight/requirements.md` y `design.md` para ver el diseño del grafo y la separación de capas.
4. Usa como referencia el archivo `app/workflows/03_supervisor_multiagent/agents.py`.

Archivos a crear en `app/workflows/04_holistic_insight/`:
- `state.py` con HolisticInsightState
- `nodes.py` con validación, detección de patrones determinista, ranking y terminales
- `prompts.py` con esquemas Pydantic y prompts del sistema
- `agents.py` con nodos LLM (`generate`, `validate`, `rewrite`)
- `graph.py` ensamblando todo

Por último, registra "holistic_insight" en `app/application/workflow_registry.py` y agrega un ejemplo a la colección de Postman.
```

**Criterios de verificación:**
- [x] Grafo ensamblado correctamente.
- [x] Nodos deterministas separados de nodos LLM.
- [x] `@audit_node` y `try/except` en todos los agentes LLM según estándar.
- [x] Ejemplo agregado en Postman Collection y funcionando end-to-end.
