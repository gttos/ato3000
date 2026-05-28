# Holistic Insight (MDL) — Requirements

## Objetivo

Generar un análisis reflexivo de dos párrafos a partir del JSON completo de estadísticas del perfil MDL del usuario. El sistema cruza todas las métricas disponibles para producir una narrativa integrada sobre sus patrones románticos, sin diagnósticos ni consejos invasivos.

## Contexto

MDL es una app de journaling romántico que registra crushes y experiencias. Las estadísticas del usuario son valiosas pero frías si se muestran como números. Este módulo las convierte en una narrativa reflexiva que:
- Aumenta la retención (el usuario encuentra valor más allá de los datos)
- Diferencia MDL de apps de journaling genéricas
- No cruza la línea de "IA terapeuta"

## Alcance — Primera Versión

**Incluye:**
- Recibir el JSON completo del endpoint `/api/statistics/overview`
- Extraer señales cruzadas de forma determinista (sin LLM en esta etapa)
- Generar narrativa de dos párrafos con LLM
- Validar tono y seguridad (determinista + LLM evaluador)
- Reescribir si la validación falla (máximo 3 intentos LLM)
- Fallback seguro si todos los reintentos fallan

**No incluye en esta versión:**
- Human-in-the-loop para revisión del insight
- Caché / expiración de insights
- Integración directa con Laravel API
- Soporte de múltiples idiomas (sólo `es`)
- Análisis de texto libre de experiencias individuales

## Criterios de Aceptación

- [ ] `POST /workflow-runs` con `workflow_type: "holistic_insight"` devuelve un `final_insight` con dos párrafos en español
- [ ] El sistema detecta al menos 5 señales cruzadas cuando el dataset tiene >= 50 crushes
- [ ] Con `totalCrushes < 5` devuelve el mensaje de datos insuficientes
- [ ] Frases prohibidas (`tóxico`, `narcisista`, `deberías dejar`, etc.) nunca aparecen en el output
- [ ] Si la validación determinista falla, el LLM evaluador NO es llamado (ahorro de tokens)
- [ ] Todos los nodos registran `NODE_STARTED` y `NODE_COMPLETED` en `workflow_events`
- [ ] El workflow respeta el estándar de `docs/workflow-coding-standard.md`

## Restricciones

- Ningún dato identificable de personas específicas llega al LLM (sin nombres, teléfonos, fotos)
- El LLM trabaja únicamente con señales semánticas agregadas, no con el JSON crudo
- El tono debe ser reflexivo-formal, no terapéutico ni motivacional
