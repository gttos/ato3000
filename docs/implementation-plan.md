# Ato3000 — Plan de Implementación

## Resumen General

El proyecto se construye de manera incremental a través de 7 fases, añadiendo cada una nuevas capacidades sobre la base de la fase anterior. Cada fase dispone de criterios de entrada y salida claros, archivos específicos, pruebas y un objetivo de aprendizaje principal.

---

## Fase 0 — Esqueleto del Proyecto y Documentos de Arquitectura

### Objetivo
Establecer la estructura del repositorio, documentación, herramientas de contenedorización, configuración de la infraestructura de bases de datos y la línea base de configuraciones para garantizar una base consistente en todas las fases posteriores.

### Archivos a crear

```
docs/                          ← Todos los documentos markdown (esta fase)
app/__init__.py
app/main.py                    ← Fábrica de aplicación FastAPI
app/api/__init__.py
app/application/__init__.py
app/domain/__init__.py
app/domain/shared/__init__.py
app/domain/shared/errors.py    ← WorkflowError, ErrorCode
app/domain/shared/value_objects.py
app/workflows/__init__.py
app/workflows/shared/__init__.py
app/workflows/shared/base_state.py
app/workflows/shared/node_result.py
app/workflows/shared/routing.py
app/ports/__init__.py
app/adapters/__init__.py
app/tools/__init__.py
app/infrastructure/__init__.py
app/infrastructure/config.py   ← Ajustes de pydantic-settings
app/workers/__init__.py
app/observability/__init__.py
requirements.txt
.env.example
README.md
Dockerfile                     ← Dockerfile para la app de Python (api/worker)
docker-compose.yml             ← Orquestación local para api, worker y postgres
pyproject.toml                 ← Configuración de pytest y de ruff
```

### Requisitos
- Python 3.12+
- Docker y Docker Compose
- `uv` o `pip` con `requirements.txt`
- Todos los archivos `__init__.py` creados en los directorios indicados.

### Criterios de aceptación
- `docker-compose config` es válido y correcto.
- `python -c "from app.main import app"` se ejecuta sin errores.
- `pytest tests/` se ejecuta con éxito (cero pruebas, cero fallos).
- `ruff check app/` pasa correctamente.
- `.env.example` documenta todas las variables de entorno necesarias, incluyendo los accesos de PostgreSQL.

### Objetivo de aprendizaje
Comprender la estructura modular del proyecto, cómo interactúan múltiples contenedores localmente y cuál es la responsabilidad de cada capa antes de escribir el primer workflow.

---

## Fase 1 — Workflow Básico Síncrono en LangGraph

### Objetivo
Construir el primer workflow de extremo a extremo (E2E): un flujo básico de clasificación con estado, sin dependencias externas. Aprender los fundamentos de StateGraph, estados tipados, nodos, bordes condicionales y el ejecutor síncrono.

### Archivos a crear/modificar

```
app/api/routes.py              ← Endpoint POST/GET /workflow-runs
app/api/schemas.py
app/application/commands.py
app/application/workflow_runner.py   ← Únicamente método run_sync
app/application/workflow_registry.py
app/infrastructure/db.py
app/infrastructure/repositories.py  ← WorkflowRunRepository
app/infrastructure/logging.py
app/adapters/fake/fake_llm_gateway.py
app/ports/llm_gateway.py
app/adapters/llm/langchain_gateway.py
app/workflows/01_basic_stateful/state.py
app/workflows/01_basic_stateful/nodes.py
app/workflows/01_basic_stateful/prompts.py
app/workflows/01_basic_stateful/graph.py
app/workflows/01_basic_stateful/README.md
tests/unit/workflows/01_basic_stateful/test_nodes.py
tests/unit/workflows/shared/test_routing.py
tests/integration/api/test_workflow_run_routes.py
tests/e2e/test_workflow_01_basic_stateful.py
```

### Nodos

```
START → classify_intent → extract_entities → validate_data →
  [missing_info] → ask_missing_info → END
  [complete]     → generate_response → END
```

### Requisitos
- LangGraph instalado e importable en el entorno.
- Variable `OPENAI_API_KEY` en el `.env` (o gateway falso de LLM activo para pruebas).
- Base de datos PostgreSQL inicializada mediante Docker Compose.

### Criterios de aceptación
- `POST /workflow-runs` con `workflow_type: "basic_stateful"` retorna 200.
- El workflow finaliza y devuelve un resultado estructurado de clasificación.
- El workflow se enruta a `ask_missing_info` cuando no se encuentra presente un `customer_id`.
- Todas las pruebas unitarias y de integración pasan correctamente.
- Eventos de auditoría esperados: `run.started`, `node.started/completed` x4, `run.completed`.

### Pruebas esperadas
- `test_classify_intent_node_success`
- `test_classify_intent_node_llm_failure`
- `test_validate_data_routes_missing_info`
- `test_validate_data_routes_complete`
- `test_full_workflow_happy_path`

### Objetivo de aprendizaje
Aprender la estructura de StateGraph, el estado basado en TypedDict, el patrón de retorno de nodos parciales, las reglas de `conditional_edges` y cómo el WorkflowRunner coordina el flujo.

---

## Fase 2 — Herramientas, Base de Datos, Lambda Falsa y Servicios Deterministas

### Objetivo
Construir el segundo workflow utilizando datos reales de clientes de la base de datos, un adaptador de AWS Lambda falso, políticas de cumplimiento, logs de auditoría y gestión de errores. Aprender el patrón completo de adaptador/puerto/herramienta (adapter/port/tool).

### Archivos a crear/modificar

```
app/domain/credit_review/entities.py     ← Customer, RiskResult, PolicyResult
app/domain/credit_review/policies.py     ← CreditPolicy, CompliancePolicy
app/domain/credit_review/services.py
app/ports/customer_repository.py
app/ports/risk_service.py
app/ports/compliance_service.py
app/adapters/db/models.py                ← Modelo ORM de Customer
app/adapters/db/customer_repo.py         ← PostgreSQLCustomerRepository
app/adapters/aws/fake_lambda.py          ← FakeLambdaRiskScoringService
app/adapters/fake/fake_customer_repo.py
app/tools/customer_tool.py
app/tools/risk_tool.py
app/tools/compliance_tool.py
app/tools/fake_lambda_tool.py
app/tools/audit_tool.py
app/observability/audit.py               ← AuditLogger
app/infrastructure/repositories.py      ← Incorporación de AuditEventRepository
app/workflows/02_tools_and_lambdas/state.py
app/workflows/02_tools_and_lambdas/nodes.py
app/workflows/02_tools_and_lambdas/policies.py
app/workflows/02_tools_and_lambdas/graph.py
app/workflows/02_tools_and_lambdas/README.md
tests/unit/domain/test_credit_policy.py
tests/unit/domain/test_compliance_policy.py
tests/unit/adapters/test_fake_lambda.py
tests/unit/tools/test_customer_tool.py
tests/integration/adapters/test_customer_repository.py
tests/e2e/test_workflow_02_tools_and_lambdas.py
```

### Nodos

```
START → load_customer → classify_intent → extract_requested_action →
        validate_customer_data → calculate_risk_with_fake_lambda →
        check_compliance_policy →
  [missing_info]          → ask_missing_info → END
  [high_risk]             → require_human_review → END (pausado)
  [approved]              → generate_manager_summary → END
```

### Requisitos
- Fase 1 completada. [x]
- Base de datos PostgreSQL activa en Docker con datos de semillas cargados.
- `FakeLambdaRiskScoringService` debe soportar inyección de banderas `simulate_timeout` y `simulate_error`.

### Criterios de aceptación
- El Workflow 02 se ejecuta de extremo a extremo correctamente para un cliente conocido.
- El flujo se interrumpe y pausa (HITL) para un cliente con calificación `risk_score > 80`.
- El componente `AuditLogger` registra todos los eventos de nodo en la tabla `workflow_events` en PostgreSQL.
- Los fallos de timeout de la Lambda falsa se capturan y agregan de forma controlada a `errors`.
- Todas las pruebas unitarias y de integración pasan correctamente.

### Pruebas esperadas
- `test_credit_policy_approves_low_risk`
- `test_credit_policy_rejects_high_debt`
- `test_compliance_policy_blocks_inactive_customer`
- `test_fake_lambda_timeout_raises_error`
- `test_fake_lambda_returns_valid_result`
- `test_customer_repo_get_by_id`
- `test_workflow_02_happy_path`
- `test_workflow_02_high_risk_pauses`

### Objetivo de aprendizaje
Comprender que LangGraph no consiste en que "todo sea un LLM". Aprender la inyección de dependencias en nodos del grafo, el patrón de política pura, el patrón de adaptador y el registro estructurado de eventos.

---

## Fase 3 — Cola de Tareas, Worker y Ejecución Asíncrona

### Objetivo
Desacoplar la ejecución del workflow de la petición HTTP. Añadir una cola de trabajos (jobs) persistida en PostgreSQL y un bucle de worker de sondeo (polling worker).

### Archivos a crear/modificar

```
app/infrastructure/queue.py              ← Implementación de WorkflowJobQueue y ORM WorkflowJob
app/workers/workflow_worker.py           ← Proceso de bucle de sondeo (WorkflowWorker)
app/application/workflow_runner.py       ← Incorporación del método enqueue()
app/api/routes.py                        ← El POST retorna 202 (queued)
app/main.py                              ← Opcional: inicio del worker en segundo plano
tests/integration/test_queue.py
tests/integration/test_worker.py
```

### Esquema de la tabla de la cola

```sql
CREATE TABLE workflow_jobs (
    job_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    workflow_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | processing | done | failed
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    created_at TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    error TEXT
);
```

### Criterios de aceptación
- `POST /workflow-runs` retorna `{status: "queued"}` y run_id de forma inmediata con código 202.
- El proceso Worker recoge la tarea de la base de datos y comienza su ejecución en menos de 5 segundos.
- La consulta `GET /workflow-runs/{run_id}` refleja dinámicamente la progresión de estados.
- El Worker gestiona reintentos automáticos para tareas fallidas reintentables hasta alcanzar `max_attempts`.
- El Worker descarta/marca como omitidos los trabajos duplicados.

### Objetivo de aprendizaje
Comprender el desacoplamiento asíncrono en sistemas de workflows, bucles de polling robustos y cómo este diseño local mapea a la perfección con SQS + ECS/Lambda en AWS.

---

## Fase 4 — Checkpointing e Intervención Humana (HITL)

### Objetivo
Persistir el estado del workflow entre las ejecuciones de los nodos y habilitar la interrupción y continuación real del grafo ante revisiones humanas (Human-in-the-loop).

### Archivos a crear/modificar

```
app/infrastructure/checkpointer.py      ← Configuración persistente de PostgresSaver
app/application/workflow_runner.py      ← Incorporación del método resume()
app/api/routes.py                       ← Endpoint POST /workflow-runs/{run_id}/resume
app/api/schemas.py                      ← Esquema de entrada de reanudación ResumeRequest
app/workflows/shared/routing.py        ← Lógica de interrupción HITL
tests/e2e/test_hitl_flow.py
```

### Funcionamiento de HITL en LangGraph

```python
# En graph.py
graph = StateGraph(ToolsWorkflowState)
# ... se añaden nodos y bordes ...
# Se compila configurando interrupción condicional ANTES del nodo de revisión humana
app = graph.compile(
    checkpointer=checkpointer,
    interrupt_before=["require_human_review"]
)

# En el método resume() del ejecutor
config = {"configurable": {"thread_id": run_id}}
# Inyectar la decisión humana en el estado persistido
app.update_state(config, {"human_decision": resume_payload})
# Reanudar la ejecución desde el checkpoint persistente
result = app.invoke(None, config)
```

### Criterios de aceptación
- El workflow se interrumpe y pausa de forma controlada en `require_human_review`, persistiendo el estado en PostgreSQL.
- El estado general cambia a `WorkflowRun.status` = `waiting_for_human_review`.
- La llamada a `POST /resume` reanuda limpiamente la ejecución en el worker desde el último checkpoint.
- El estado final cambia a `completed` o `failed` tras la continuación.
- Todos los eventos de pausa e intervención humana se registran de forma auditable.

### Objetivo de aprendizaje
Aprender en profundidad el funcionamiento del checkpointer persistente de LangGraph, los flujos de interrupción condicional y los mecanismos seguros de actualización de estado.

---

## Fase 5 — Supervisor y Subagentes (Workflow 03)

### Objetivo
Construir el tercer workflow implementando un nodo supervisor y múltiples subagentes y componentes especializados.

### Archivos a crear/modificar

```
app/workflows/03_supervisor_multiagent/state.py
app/workflows/03_supervisor_multiagent/agents.py
app/workflows/03_supervisor_multiagent/nodes.py
app/workflows/03_supervisor_multiagent/prompts.py
app/workflows/03_supervisor_multiagent/graph.py
app/workflows/03_supervisor_multiagent/README.md
tests/e2e/test_workflow_03_supervisor_multiagent.py
```

### Composición de Agentes

| Agente/Nodo | Tipo | Responsabilidad |
|---|---|---|
| `supervisor` | Enrutamiento determinista | Decide qué agente/nodo corre a continuación |
| `document_agent` | LLM | Extrae entidades estructuradas a partir de documentos |
| `risk_agent` | Determinista + LLM | Calcula riesgos y genera justificaciones semánticas |
| `compliance_agent` | Determinista | Evalúa reglas fijas de cumplimiento normativo |
| `summary_agent` | LLM | Generates el resumen ejecutivo final para humanos |

### Criterios de aceptación
- El nodo supervisor enruta la transacción de forma lógica e independiente a cada subagente.
- Cada subagente retorna actualizaciones parciales de estado de forma atómica.
- Se desencadena la intervención humana (HITL) en casos con desviaciones o riesgos altos.
- Se registran eventos de auditoría independientes por la actividad de cada subagente.
- Pruebas E2E exitosas cubriendo la ruta feliz y flujos con intervención humana.

### Objetivo de aprendizaje
Aprender patrones avanzados de orquestación multi-agente e híbridos (LLM + deterministas) con fronteras operativas claras.

---

## Fase 6 — Observabilidad, Cobertura de Pruebas y Notas de Producción

### Objetivo
Estabilizar y sistematizar la observabilidad del sistema completo, garantizar una cobertura de pruebas robusta y documentar las brechas operativas frente a entornos reales de producción.

### Archivos a crear/modificar

```
app/observability/audit.py              ← Decorador automatizado @audit_node
app/observability/metrics.py            ← Contadores y métricas básicas
app/observability/tracing.py            ← Propagación lógica de correlation_id en logs
docs/production-notes.md
tests/                                  ← Rellenar cualquier brecha de cobertura de pruebas
```

### Decorador `@audit_node`

```python
def audit_node(node_name: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(state, *args, **kwargs):
            audit.emit(NODE_STARTED, node=node_name, run_id=state["run_id"])
            start = time.time()
            try:
                result = fn(state, *args, **kwargs)
                audit.emit(NODE_COMPLETED, node=node_name, duration_ms=elapsed(start))
                return result
            except Exception as e:
                audit.emit(NODE_FAILED, node=node_name, error=str(e))
                raise
        return wrapper
    return decorator
```

### Criterios de aceptación
- Cada nodo de los grafos emite eventos estructurados de inicio y finalización de manera automática.
- El endpoint `GET /workflow-runs/{run_id}/events` retorna la línea de tiempo completa ordenada.
- La cobertura global de código (`coverage`) alcanza o supera el 80% en todos los módulos.
- El documento `production-notes.md` detalla con honestidad la transición a entornos de AWS reales (boto3, SQS, RDS Aurora, auth, secretos, etc.).

### Objetivo de aprendizaje
Aprender patrones reales de observabilidad, trazabilidad distribuida e instrumentación automática en motores agénticos.

---

## Resumen del Mapa de Fases

| Fase | Foco | Patrón Clave |
|---|---|---|
| 0 | Esqueleto del monorepo y docs | Estructura modular del proyecto y Docker Compose |
| 1 | Workflow básico en LangGraph | StateGraph, estados tipados y enrutamiento condicional |
| 2 | Herramientas + DB + Lambda falsa | ✅ Puertos, adaptadores, políticas y eventos |
| 3 | Cola de tareas + Worker | Desacoplamiento asíncrono y persistencia transaccional |
| 4 | Checkpointing + HITL | Interrupción, checkpoints PostgresSaver y reanudación |
| 5 | Supervisor + Subagentes | ✅ Orquestación multi-agente híbrida |
| 6 | Observability + Pruebas | ✅ Instrumentación automatizada y endurecimiento para producción |
