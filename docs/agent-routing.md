# Ato3000 — AI Agent Context Router

> **⚠️ ATENCIÓN AGENTES DE IA (Antigravity, Jules, Codex, etc.):**
> Este es tu punto de entrada oficial. Antes de escribir una sola línea de código, debes identificar qué tipo de tarea estás haciendo y seguir el flujo de lectura exacto descrito aquí.

Este enrutador reemplaza los viejos prompts de fases por un sistema basado en features. Su objetivo es evitar que satures tu ventana de contexto y garantizar que respetes los estándares arquitectónicos del proyecto.

---

## 1. Enrutador de Tareas

Identificá qué te pidió el usuario y seguí **únicamente** los pasos de esa fila.

| Tipo de Tarea | Paso 1 (Proceso) | Paso 2 (Lectura Obligatoria) | Paso 3 (Referencias Opcionales) |
|---|---|---|---|
| **Crear un Workflow / Feature Nueva** | 1. Leer [`docs/standards/documentation-standard.md`](standards/documentation-standard.md)<br>2. Crear la carpeta en `docs/workflows/` (si es lógica AI) o `docs/features/` (si es infra/API)<br>3. Escribir `requirements.md` y `design.md` y pedir validación. | 1. [`docs/standards/workflow-coding-standard.md`](standards/workflow-coding-standard.md)<br>2. [`docs/standards/workflow-design.md`](standards/workflow-design.md) | `docs/core/architecture.md`<br>`docs/core/json-contracts.md` |
| **Modificar un Workflow Existente** | 1. Leer el `README.md` y `design.md` específico del workflow dentro de `docs/workflows/[workflow]/`<br>2. Actualizar esos documentos si el diseño cambia. | 1. [`docs/standards/workflow-coding-standard.md`](standards/workflow-coding-standard.md) | `docs/learning/code-walkthrough.md` |
| **Integrar API externa o DB nueva** | 1. Diseñar el cambio en el `design.md` de la feature correspondiente en `docs/features/`.<br>2. Asegurar que la lógica viva en `app/adapters/` y la interfaz en `app/ports/`. | 1. [`docs/core/architecture.md`](core/architecture.md)<br>2. [`docs/core/design.md`](core/design.md) | `docs/core/alternatives.md` |
| **Escribir o arreglar Tests** | 1. Ejecutar tests primero usando `docker compose exec api pytest` | 1. [`docs/standards/testing-strategy.md`](standards/testing-strategy.md) | Ninguna. Mantener el contexto limpio. |

---

## 2. Reglas Globales (No Negociables)

Sin importar la tarea, todo código generado en este repositorio debe cumplir lo siguiente:

1. **Documentación Feature-First**: Nunca empieces a codear una feature nueva sin haber creado primero su `requirements.md`, `design.md` y `task.md` en `docs/features/`.
2. **Estándar de Nodos**: Todo nodo LLM lleva `@audit_node` y `try/except`. Todo enrutador usa la clave `errors` del estado. (Detallado en `docs/standards/workflow-coding-standard.md`).
3. **100% Docker**: Nunca ejecutes comandos de Python o `pip` directamente en el host del usuario. Todo ocurre mediante `docker compose exec api ...`.
4. **Cero LLM en BD**: Los LLM generan output estructurado que luego el sistema valida. Los LLM jamás ejecutan llamadas directas a BD o infraestructura externa.
5. **No Placeholders**: Nunca dejes un `# TODO` o `pass` en código final. El archivo debe ser completamente funcional.
