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
   docker-compose up -d --build
   ```
   Esto levantará e interconectará:
   - `db`: Instancia de base de datos PostgreSQL en el puerto `5432`
   - `api`: Aplicación FastAPI expuesta en el puerto `8000`
   - `worker`: Demonio worker que realiza sondeo de trabajos (jobs) en la cola

3. **Cargar Semillas de Datos de Clientes:**
   Inicializa los datos de prueba en la base de datos PostgreSQL ejecutándose dentro del contenedor:
   ```bash
   docker-compose exec api python scripts/seed_db.py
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
docker-compose up

# Iniciar los contenedores en segundo plano (detached mode)
docker-compose up -d

# Visualizar logs consolidados de todos los servicios
docker-compose logs -f

# Visualizar logs únicamente de un servicio (por ejemplo, el worker)
docker-compose logs -f worker

# Detener y eliminar los contenedores y redes creadas
docker-compose down
```

### Uso de la CLI (dentro de los contenedores Docker)

Interactúa directamente con las operaciones ejecutando comandos CLI dentro del contenedor del servicio `api`:

```bash
# Ejecutar un workflow de forma síncrona
docker-compose exec api python -m app.cli run-workflow --type basic_stateful --input '{"message": "Quiero revisar mi crédito"}'

# Consultar el estado de un workflow run
docker-compose exec api python -m app.cli get-run <run_id>

# Reanudar un workflow pausado en espera de intervención humana (HITL)
docker-compose exec api python -m app.cli resume-run <run_id> --payload '{"approved": true, "reviewer_id": "analyst_1", "notes": "OK"}'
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
docker-compose exec api pytest tests/ -v

# Ejecutar únicamente pruebas unitarias (muy rápidas, DB mockeada)
docker-compose exec api pytest tests/unit/ -v

# Ejecutar únicamente pruebas de integración
docker-compose exec api pytest tests/integration/ -v

# Ejecutar únicamente pruebas extremo a extremo (E2E)
docker-compose exec api pytest tests/e2e/ -v

# Ejecutar pruebas y generar un reporte de cobertura de código
docker-compose exec api pytest tests/ --cov=app --cov-report=html
```

---

## Índice de Documentación

| Documento | Descripción |
|---|---|
| [`docs/requirements.md`](docs/requirements.md) | Metas del proyecto, alcance y restricciones técnicas |
| [`docs/architecture.md`](docs/architecture.md) | Capas de software, responsabilidades y reglas de dependencias |
| [`docs/design.md`](docs/design.md) | Modelos principales, firmas de interfaces y ciclos de vida de workflows |
| [`docs/alternatives.md`](docs/alternatives.md) | Decisiones arquitectónicas estructuradas y ventajas/desventajas evaluadas |
| [`docs/implementation-plan.md`](docs/implementation-plan.md) | Plan fase por fase detallado con criterios de aceptación |
| [`docs/json-contracts.md`](docs/json-contracts.md) | Contratos JSON detallados para la API y eventos internos |
| [`docs/testing-strategy.md`](docs/testing-strategy.md) | Filosofía e inventario detallado de pruebas unitarias, integración y E2E |
| [`docs/production-notes.md`](docs/production-notes.md) | Limitaciones del lab y arquitectura detallada para la migración a AWS |
| [`docs/workflow-design.md`](docs/workflow-design.md) | Guía de 12 pasos para diseñar e implementar un nuevo workflow desde cero |
| [`docs/interview-prep.md`](docs/interview-prep.md) | Cuestionario detallado de preparación para entrevistas técnicas |
| [`docs/jules-prompts/`](docs/jules-prompts/) | Instrucciones y prompts de ejecución técnica para cada fase de desarrollo |

---

## Fases de Implementación

| Fase | Estado | Enfoque Principal |
|---|---|---|
| 0 — Esqueleto | ✅ | Estructura base del monorepo, configuración de Pydantic y Docker Compose |
| 1 — Workflow Básico | ⬜ | Fundamentos de StateGraph de LangGraph, runner síncrono y API HTTP |
| 2 — Herramientas + DB + Lambda | ⬜ | Puertos, adaptadores (PostgreSQL), políticas de negocio y registro de auditoría |
| 3 — Cola + Worker | ⬜ | Desacoplamiento de procesos asíncronos y bucle de worker |
| 4 — Checkpointing + HITL | ⬜ | Pausas con interrupción condicional de LangGraph y reanudación vía API |
| 5 — Supervisor | ⬜ | Orquestación multi-agente con supervisor de transiciones y subagentes |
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

Consulta [`docs/alternatives.md`](docs/alternatives.md) para examinar el registro de decisiones técnicas completo.

### Running the Worker (Phase 3+)

To process queued workflow runs asynchronously, start the standalone worker:
```bash
python -m app.workers.workflow_worker
```
Or via docker-compose:
```bash
docker compose up -d worker
```
