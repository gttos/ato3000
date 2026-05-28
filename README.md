# Ato3000 — Laboratorio de Workflows Agénticos

Un laboratorio de ingeniería basado en Python, FastAPI y LangGraph para aprender y practicar el diseño y la implementación de **workflows agénticos, con estado (stateful) y observables**.

## Propósito

Este laboratorio prepara para un rol de ingeniería backend e IA que trabaje con LangGraph + AWS, reemplazando las automatizaciones tipo n8n con sistemas de workflows programáticos, testeables y auditables.

**No** es un sistema de producción. Es una plataforma de aprendizaje seria y estructurada que produce artefactos de ingeniería reales: código tipado, módulos testeados, decisiones documentadas y elecciones de arquitectura defendibles.

---

## Arquitectura

```
API / CLI → WorkflowRunner → Cola/Worker → LangGraph → Nodos → Resultado/Auditoría
```

**Capas:**
- `app/api/` — Endpoints HTTP de FastAPI
- `app/application/` — Componentes WorkflowRunner, WorkflowRegistry y Comandos
- `app/workflows/` — Grafos de LangGraph, estados tipados, nodos y lógica de enrutamiento
- `app/domain/` — Reglas de negocio puras (entidades, políticas y objetos de valor)
- `app/ports/` — Interfaces abstractas de puertos (Protocol)
- `app/adapters/` — Implementaciones de puertos (base de datos, Lambda falsa, integraciones LLM)
- `app/tools/` — Herramientas de LangChain que envuelven los puertos correspondientes
- `app/infrastructure/` — Configuración de base de datos, cola, checkpointer, variables de entorno y logs
- `app/workers/` — Proceso worker de sondeo (polling worker)
- `app/observability/` — Registro de auditoría, métricas e historial de eventos

Consulta [`docs/architecture.md`](docs/architecture.md) para acceder al diagrama de arquitectura completo.

---

## Workflows (Casos de Uso)

| Caso de Uso | Enfoque Principal | Patrones Clave |
|---|---|---|
| [`01_basic_stateful`](app/workflows/01_basic_stateful/README.md) | Fundamentos de LangGraph | StateGraph, estados tipados y enrutamiento condicional |
| [`02_tools_and_lambdas`](app/workflows/02_tools_and_lambdas/README.md) | Integraciones reales | Herramientas, Lambda falsa, políticas, HITL y auditoría |
| [`03_supervisor_multiagent`](app/workflows/03_supervisor_multiagent/README.md) | Orquestación multi-agente | Patrón Supervisor, subagentes y límites de LLM vs lógica determinista |
| [`04_holistic_insight`](app/workflows/04_holistic_insight/README.md) | Análisis holístico de perfil | Detección de señales cruzadas, generación reflexiva LLM y validación de tono |

---

## Configuración e Inicio (Exclusivo con Docker)

### Requisitos Previos

- Motor de Docker y Docker Compose instalado

### Primeros Pasos

1. **Configurar el Entorno:**
   Crea un archivo `.env` a partir de la plantilla de ejemplo e inserta tus credenciales de OpenAI:
   ```bash
   cp .env.example .env
   # Edita el archivo .env e introduce tu clave en OPENAI_API_KEY
   ```

2. **Iniciar Todos los Servicios:**
   Levanta todos los servicios contenedorizados (base de datos, API y worker) en segundo plano:
   ```bash
   docker compose up -d --build
   ```
   Esto levantará e interconectará:
   - `db`: Instancia de base de datos PostgreSQL en el puerto `5432`
   - `api`: Aplicación FastAPI expuesta en el puerto `8000`
   - `worker`: Demonio worker que realiza sondeo de trabajos (jobs) en la cola

3. **Cargar Semillas de Datos de Clientes:**
   Inicializa los datos de prueba en la base de datos PostgreSQL ejecutándose dentro del contenedor:
   ```bash
   docker compose exec api python scripts/seed_db.py
   ```

### Variables de Entorno

| Variable | Valor por Defecto | Descripción |
|---|---|---|
| `OPENAI_API_KEY` | — | Clave obligatoria para el funcionamiento de los nodos de LLM |
| `OPENAI_MODEL` | `gpt-4o-mini` | Modelo del LLM a utilizar por defecto |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@db:5432/ato3000` | Cadena de conexión para la base de datos PostgreSQL del monorepo |
| `CHECKPOINT_DB_URL` | `postgresql://postgres:postgres@db:5432/ato3000` | Cadena de conexión para el checkpointer PostgresSaver de LangGraph |
| `LOG_LEVEL` | `INFO` | Nivel de registro de logs |
| `WORKER_POLL_INTERVAL_SECONDS` | `2` | Frecuencia de sondeo de tareas del Worker |
| `WORKER_MAX_ATTEMPTS` | `3` | Intentos máximos de procesamiento de una tarea |
| `ENVIRONMENT` | `development` | Nombre del entorno |

---

## Operaciones y Comandos Útiles (Docker Compose)

### Comandos del Servicio

```bash
# Iniciar todos los contenedores en primer plano (foreground)
docker compose up

# Iniciar los contenedores en segundo plano (detached mode)
docker compose up -d

# Visualizar logs consolidados de todos los servicios
docker compose logs -f

# Visualizar logs únicamente de un servicio (por ejemplo, el worker)
docker compose logs -f worker

# Detener y eliminar los contenedores y redes creadas
docker compose down
```

### Uso de la CLI (dentro de los contenedores Docker)

Interactúa directamente con las operaciones ejecutando comandos CLI dentro del contenedor del servicio `api`:

```bash
# Ejecutar un workflow de forma síncrona
docker compose exec api python -m app.cli run-workflow --type basic_stateful --input '{"message": "Quiero revisar mi crédito"}'

# Consultar el estado de un workflow run
docker compose exec api python -m app.cli get-run <run_id>

# Reanudar un workflow pausado en espera de intervención humana (HITL)
docker compose exec api python -m app.cli resume-run <run_id> --payload '{"approved": true, "reviewer_id": "analyst_1", "notes": "OK"}'
```

---

## Endpoints de la API

```
POST   /workflow-runs                      # Crear y encolar una nueva ejecución de workflow
GET    /workflow-runs/{run_id}             # Obtener el estado y el resultado de una ejecución
GET    /workflow-runs/{run_id}/events      # Obtener el registro de auditoría completo
POST   /workflow-runs/{run_id}/resume      # Reanudar un workflow pausado por intervención humana (HITL)
```

### Ejemplo: Crear un Workflow Run

```bash
curl -X POST http://localhost:8000/workflow-runs \
  -H "Content-Type: application/json" \
  -d '{
    "workflow_type": "tools_and_lambdas",
    "input": {
      "customer_id": "C001",
      "message": "Necesito revisar si puedo ampliar mi línea de crédito"
    },
    "metadata": {"source": "api", "requested_by": "user_456"}
  }'
```

---

## Ejecución de Pruebas (Tests)

Todas las pruebas deben ser ejecutadas dentro del contenedor de Docker `api` para asegurar un entorno consistente e integración aislada con PostgreSQL de pruebas:

```bash
# Ejecutar todas las pruebas de la suite
docker compose exec api pytest tests/ -v

# Ejecutar únicamente pruebas unitarias (muy rápidas, DB mockeada)
docker compose exec api pytest tests/unit/ -v

# Ejecutar únicamente pruebas de integración
docker compose exec api pytest tests/integration/ -v

# Ejecutar únicamente pruebas extremo a extremo (E2E)
docker compose exec api pytest tests/e2e/ -v

# Ejecutar pruebas y generar un reporte de cobertura de código
docker compose exec api pytest tests/ --cov=app --cov-report=html
```

---

## Índice de Documentación

| Documento | Descripción |
|---|---|
| [`docs/core/architecture.md`](docs/core/architecture.md) | Capas de software, responsabilidades y reglas de dependencias |
| [`docs/core/design.md`](docs/core/design.md) | Modelos principales, firmas de interfaces y ciclos de vida de workflows |
| [`docs/core/alternatives.md`](docs/core/alternatives.md) | Decisiones arquitectónicas estructuradas y ventajas/desventajas evaluadas |
| [`docs/core/json-contracts.md`](docs/core/json-contracts.md) | Contratos JSON detallados para la API y eventos internos |
| [`docs/standards/workflow-coding-standard.md`](docs/standards/workflow-coding-standard.md) | ⭐ **Estándar obligatorio de código para todo workflow nuevo** (auditoría, errores, patrones) |
| [`docs/standards/workflow-design.md`](docs/standards/workflow-design.md) | Guía de 12 pasos para diseñar e implementar un nuevo workflow desde cero |
| [`docs/standards/testing-strategy.md`](docs/standards/testing-strategy.md) | Filosofía e inventario detallado de pruebas unitarias, integración y E2E |
| [`docs/standards/documentation-standard.md`](docs/standards/documentation-standard.md) | ⭐ **Estándar de documentación obligatoria (Requirements, Design, Task)** |
| [`docs/learning/study-guide.md`](docs/learning/study-guide.md) | Guía de estudio general para repasar el proyecto y arquitectura de LangGraph |
| [`docs/learning/code-walkthrough.md`](docs/learning/code-walkthrough.md) | Explicación profunda de código (lifecycle y agentes) detrás de los flujos |
| [`docs/learning/interview-prep.md`](docs/learning/interview-prep.md) | Cuestionario detallado de preparación para entrevistas técnicas |
| [`docs/learning/production-notes.md`](docs/learning/production-notes.md) | Limitaciones del lab y arquitectura detallada para la migración a AWS |
| [`docs/features/`](docs/features/) | Tareas e implementaciones de Infraestructura/API |
| [`docs/workflows/`](docs/workflows/) | Tareas e implementaciones de Grafos y Agentes |

---

## Guía para Agentes de IA (Antigravity / Jules)

> ⚠️ **Si sos un agente de IA trabajando en este proyecto, leé esto antes de escribir cualquier código.**

Este proyecto tiene convenciones estrictas que deben respetarse en toda nueva funcionalidad. Antes de implementar cualquier workflow, grafo o nodo, seguí este orden de lectura:

### Orden de Lectura Obligatorio al Iniciar una Tarea Nueva

1. **[`docs/agent-routing.md`](docs/agent-routing.md)** — **PUNTO DE ENTRADA OFICIAL**. Abre este archivo antes de hacer nada. Contiene la tabla de enrutamiento que te dirá exactamente qué leer según lo que te haya pedido el usuario.
2. **[`README.md`](README.md)** ← estás aquí. Entendé la arquitectura general y los workflows existentes.
3. **[`docs/standards/documentation-standard.md`](docs/standards/documentation-standard.md)** — Si vas a crear una feature o workflow, leé esto para crear la estructura de tres archivos (`requirements`, `design`, `task`).
4. **[`docs/standards/workflow-coding-standard.md`](docs/standards/workflow-coding-standard.md)** — Reglas estrictas de código para nuevos grafos LangGraph.

### Reglas No Negociables

| Regla | Dónde está documentada |
|---|---|
| Todo nodo con LLM necesita `@audit_node` y `try/except` | [`workflow-coding-standard.md` § 3 y § 4](docs/standards/workflow-coding-standard.md) |
| Ningún nodo retorna el estado completo (`{**state, ...}`) | [`workflow-coding-standard.md` § 5](docs/standards/workflow-coding-standard.md) |
| Los nodos con LLM van en `agents.py`, los deterministas en `nodes.py` | [`workflow-coding-standard.md` § 1](docs/standards/workflow-coding-standard.md) |
| Todo nuevo `workflow_type` debe registrarse en `WorkflowRegistry` | [`workflow-coding-standard.md` § 8](docs/standards/workflow-coding-standard.md) |
| Los enrutadores leen `errors` como primera condición | [`workflow-coding-standard.md` § 7](docs/standards/workflow-coding-standard.md) |
| Los workflows existentes son la referencia de implementación | [`03_supervisor_multiagent/`](app/workflows/03_supervisor_multiagent/) |

### Workflows de Referencia

Antes de codear, revisá el workflow más complejo para ver cómo se aplican los estándares en la práctica:

- **Referencia principal (más completa):** [`03_supervisor_multiagent/`](app/workflows/03_supervisor_multiagent/) — tiene `@audit_node`, `try/except` en todos los agentes, supervisor con enrutamiento condicional, HITL con checkpointer.
- **Referencia de análisis holístico:** [`04_holistic_insight/`](app/workflows/04_holistic_insight/) — muestra cómo separar la extracción de señales deterministas de la generación LLM, con loop de validación y reescritura.

---

## Fases de Implementación

| Fase | Estado | Enfoque Principal |
|---|---|---|
| 0 — Esqueleto | ✅ | Estructura base del monorepo, configuración de Pydantic y Docker Compose |
| 1 — Workflow Básico | ✅ | Fundamentos de StateGraph de LangGraph, runner síncrono y API HTTP |
| 2 — Herramientas + DB + Lambda | ✅ | Puertos, adaptadores (PostgreSQL), políticas de negocio y registro de auditoría |
| 3 — Cola + Worker | ✅ | Desacoplamiento de procesos asíncronos y bucle de worker |
| 4 — Checkpointing + HITL | ✅ | Pausas con interrupción condicional de LangGraph y reanudación vía API |
| 5 — Supervisor | ✅ | Orquestación multi-agente con supervisor de transiciones y subagentes |
| 6 — Observabilidad + Tests | ✅ | Decoradores e instrumentación global con cobertura global de código ≥ 80% |
| 7 — Notas de Producción | ✅ | Documentación reflexiva, migración a AWS, diseño de workflows y checklist de entrevistas |

---

## Decisiones Clave de Diseño

- **Infraestructura**: Entorno local contenedorizado al 100% mediante Docker Compose compuesto por contenedores dedicados para la API, Worker y la base de datos PostgreSQL.
- **Cola de Tareas**: Cola basada en tabla de base de datos en PostgreSQL (no Redis) — totalmente inspeccionable por SQL, determinista en pruebas y sin requerir infraestructura adicional externa.
- **Checkpointer**: Uso exclusivo y persistente de `PostgresSaver` ejecutándose en el contenedor de base de datos de Docker (soporta perfectamente concurrencia de workers).
- **Lambda Falsa**: Adaptador local escrito en Python bajo puerto `RiskScoringService` — de fácil intercambio por llamadas a Lambdas reales mediante `boto3`.
- **Límites de LLM**: Los LLM se dedican exclusivamente a tareas de clasificación, extracción estructurada de textos y generación — jamás escriben en base de datos ni ejecutan llamadas directas a APIs de infraestructura.
- **Estilo de Arquitectura**: Arquitectura Modular y Hexagonal ligera — basada en puertos y adaptadores, sin sobrediseñar agregados ni event sourcing.

Consulta [`docs/core/alternatives.md`](docs/core/alternatives.md) para examinar el registro de decisiones técnicas completo.

### Running the Worker (Phase 3+)

To process queued workflow runs asynchronously, start the standalone worker:
```bash
python -m app.workers.workflow_worker
```
Or via docker-compose:
```bash
docker compose up -d worker
```
