# Feature Documentation Standard — Ato3000

> **Cualquier agente de IA o desarrollador que inicie una tarea nueva debe crear esta estructura ANTES de escribir código.**

Cada feature, caso de uso o workflow nuevo genera su propia carpeta en `docs/features/[nombre-feature]/` con exactamente tres archivos:

---

## Estructura de Carpeta

```
docs/features/
  [nombre-feature]/
    requirements.md   ← QUÉ se hace. Relevamiento y alcance.
    design.md         ← CÓMO se hace. Diseño técnico y decisiones.
    task.md           ← FASES con prompts de ejecución y tracking de estado.
```

**Convención de nombres:** `kebab-case`, descriptivo, sin números de fase.
Ejemplos: `holistic-insight`, `error-reporting`, `user-onboarding-flow`.

---

## `requirements.md` — Template

```markdown
# [Nombre de la Feature] — Requirements

## Objetivo
[Una o dos frases sobre el objetivo funcional.]

## Contexto
[Por qué se necesita esta feature. Qué problema resuelve.]

## Alcance
[Qué incluye y qué NO incluye esta primera versión.]

## Métricas de Éxito / Criterios de Aceptación
- [ ] [Criterio verificable 1]
- [ ] [Criterio verificable 2]

## Restricciones
- [Restricción técnica o de producto]
```

---

## `design.md` — Template

```markdown
# [Nombre de la Feature] — Design

## Decisiones de Arquitectura
[Qué capas toca, qué patrones usa, alternativas consideradas.]

## Diagrama / Flujo
[Diagrama del grafo o flujo de datos si aplica.]

## Estructura de Archivos
[Qué archivos se crean, modifican o eliminan.]

## Estado / Contratos de Datos
[State TypedDict, schemas Pydantic, contratos API si aplica.]

## Referencias Técnicas
- [Link a workflow-coding-standard.md](workflow-coding-standard.md)
- [Link a arquitectura u otros docs relevantes](../core/architecture.md)
```

---

## `task.md` — Template

```markdown
# [Nombre de la Feature] — Tasks

## Estado General
🟡 En progreso / ✅ Completado / 🔴 Bloqueado

---

## Fase 1: [Nombre de la Fase]
**Estado:** [ ] Pendiente / [/] En progreso / [x] Completado y verificado

**Prompt para el agente:**
\`\`\`
[Prompt completo y autocontenido para enviar a Jules, Codex u otro agente.
Debe incluir: contexto, archivos a leer primero, qué hacer exactamente,
qué no hacer, criterios de aceptación de ESTA fase.]
\`\`\`

**Criterios de verificación:**
- [ ] [Qué revisar para marcar esta fase como done]

---

## Fase 2: [Nombre de la Fase]
...
```

---

## Reglas

1. **Un agente no empieza a codear sin que existan los tres archivos.**
2. **El `task.md` contiene prompts autocontenidos** — cada fase debe poder enviarse a cualquier herramienta (Jules, Codex, Antigravity) sin contexto adicional.
3. **Las fases se marcan como `[x]` solo cuando el código fue mergeado y los criterios de verificación pasaron.**
4. **Los prompts de `task.md` siempre incluyen** la instrucción de leer `README.md` y `docs/standards/workflow-coding-standard.md` antes de codear.
5. **El `design.md` es una decisión, no un borrador.** Si el diseño cambia durante la implementación, se actualiza aquí.

---

## Workflows y Features Existentes

| Nombre | Tipo | Estado | Carpeta |
|---|---|---|---|
| Project Skeleton (Fases 0, 2-4, 6) | Feature | ✅ Completado | [`../features/001-skeleton/`](../features/001-skeleton/) |
| Basic Stateful Workflow (Fase 1) | Workflow | ✅ Completado | [`../workflows/0001-basic-stateful/`](../workflows/0001-basic-stateful/) |
| Supervisor Multiagent (Fase 5) | Workflow | ✅ Completado | [`../workflows/0003-supervisor-multiagent/`](../workflows/0003-supervisor-multiagent/) |
| Holistic Insight (MDL) | Workflow | ✅ Completado | [`../workflows/0004-holistic-insight/`](../workflows/0004-holistic-insight/) |
