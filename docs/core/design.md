# Ato3000 — Diseño

## 1. Mapa de Módulos

```
app/
├── api/                           → Únicamente puntos de entrada HTTP
├── application/                   → Casos de uso: iniciar workflow, consultar estado
├── domain/                        → Reglas de negocio puras, sin infraestructura
├── workflows/                     → LangGraph: estado, nodos, grafos, enrutamiento
├── ports/                         → Interfaces abstractas (Protocol/ABC)
├── adapters/                      → Implementaciones concretas de puertos
├── tools/                         → Herramientas de LangChain que envuelven puertos
├── infrastructure/                → DB, cola, checkpointer, config, logs
├── workers/                       → Worker de sondeo (polling worker)
└── observability/                 → Auditoría, métricas, trazado (tracing)
```

---

## 2. Modelos Principales

### WorkflowRun (Mapeador ORM + Dominio)

```python
class WorkflowRun:
    run_id: str                    # UUID, clave primaria
    correlation_id: str           # UUID, para trazabilidad entre sistemas
    workflow_type: str             # "basic_stateful" | "tools_and_lambdas" | ...
    status: WorkflowStatus        # Enum: queued | running | waiting_for_human_review | ...
    input: dict                   # Payload de entrada original
    result: dict | None           # Resultado final
    errors: list[dict] | None     # Lista de WorkflowError
    checkpoint_thread_id: str     # = run_id (usado por el checkpointer de LangGraph)
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
```

### WorkflowStatus (Estados)

```python
class WorkflowStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_FOR_INPUT = "waiting_for_input"
    WAITING_FOR_HUMAN_REVIEW = "waiting_for_human_review"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
```

### WorkflowEvent (Registro de Auditoría)

```python
class WorkflowEvent:
    event_id: str
    run_id: str
    correlation_id: str
    workflow_type: str
    node: str | None
    event_type: WorkflowEventType  # Enum
    status: str | None             # "success" | "failure"
    timestamp: datetime
    duration_ms: int | None
    metadata: dict
```

### WorkflowEventType (Tipos de Evento)

```python
class WorkflowEventType(str, Enum):
    RUN_REQUESTED = "workflow.run.requested"
    RUN_STARTED = "workflow.run.started"
    NODE_STARTED = "workflow.node.started"
    NODE_COMPLETED = "workflow.node.completed"
    NODE_FAILED = "workflow.node.failed"
    TOOL_CALLED = "workflow.tool.called"
    HUMAN_REVIEW_REQUIRED = "workflow.human_review_required"
    RUN_COMPLETED = "workflow.run.completed"
    RUN_FAILED = "workflow.run.failed"
```

### WorkflowError

```python
class WorkflowError(BaseModel):
    code: str
    message: str
    node: str | None = None
    retryable: bool = False
    severity: Literal["info", "warning", "error", "critical"] = "error"
    metadata: dict[str, Any] = {}
```

### BaseWorkflowState (TypedDict)

```python
class BaseWorkflowState(TypedDict):
    run_id: str
    correlation_id: str
    workflow_type: str
    input: dict[str, Any]
    errors: Annotated[list[dict], operator.add]       # append-only (solo adición)
    audit_events: Annotated[list[dict], operator.add]  # append-only (solo adición)
    status: str
    metadata: dict[str, Any]
```

### HumanReviewRequest (Petición de Revisión Humana)

```python
class HumanReviewRequest(BaseModel):
    run_id: str
    reason: str
    required_role: str
    resume_payload_schema: dict
    context: dict
```

### ToolCallRecord (Registro de Llamada a Herramienta)

```python
class ToolCallRecord(BaseModel):
    tool_name: str
    input: dict
    output: dict | None
    error: WorkflowError | None
    duration_ms: int
    timestamp: datetime
```

### NodeResult

```python
class NodeResult(BaseModel):
    success: bool
    data: dict | None
    error: WorkflowError | None
    tool_calls: list[ToolCallRecord] = []
    routing_signal: str | None
```

---

## 3. Puertos (Interfaces)

```python
# ports/customer_repository.py
class CustomerRepository(Protocol):
    def get_by_id(self, customer_id: str) -> Customer | None: ...
    def search(self, query: str) -> list[Customer]: ...

# ports/risk_service.py
class RiskScoringService(Protocol):
    def calculate(self, customer: Customer, context: dict | None) -> RiskResult: ...

# ports/compliance_service.py
class ComplianceService(Protocol):
    def check(self, customer: Customer, risk: RiskResult) -> PolicyResult: ...

# ports/llm_gateway.py
class LLMGateway(Protocol):
    def classify_intent(self, text: str) -> IntentClassification: ...
    def extract_entities(self, text: str, schema: type[T]) -> T: ...
    def generate_summary(self, context: dict) -> str: ...
```

---

## 4. Ciclo de Vida del Workflow

### Ruta Síncrona (Fase 1)

```
POST /workflow-runs
  → CreateWorkflowRunRequest es validado por FastAPI
  → Se crea el RunWorkflowCommand
  → Se ejecuta WorkflowRunner.run_sync():
      1. Se crea el registro de WorkflowRun en base de datos (status=running)
      2. Evento de auditoría: workflow.run.started
      3. Se obtiene el grafo de WorkflowRegistry
      4. Se construye el estado inicial a partir del comando
      5. Se ejecuta graph.invoke(initial_state, config)
      6. Se actualiza el WorkflowRun (status=completed|failed)
      7. Evento de auditoría: workflow.run.completed|failed
  → Retorna el WorkflowRunResponse
```

### Ruta Asíncrona (Fase 3+)

```
POST /workflow-runs → Retorna 202 Accepted
  → Se crea el registro de WorkflowRun (status=queued)
  → Se inserta el WorkflowJob en la tabla workflow_jobs
  → Retorna inmediatamente {run_id, status: "queued"}

[Bucle de sondeo del Worker]
  → Obtiene el trabajo (job) pendiente más antiguo de la cola
  → Marca el trabajo como "processing"
  → Llama a WorkflowRunner.run_sync(command, run_id=job.run_id)
  → Marca el trabajo como "done" o "failed" (con reintento si es reintentable)
```

---

## 5. Reglas de Diseño de Nodos

Cada nodo es una función de Python que cumple con:

1. Lee del `state` (TypedDict) — jamás lo muta de forma directa.
2. Retorna un **diccionario parcial** (LangGraph lo fusiona automáticamente con el estado existente).
3. Nunca lanza excepciones de manera directa — todos los errores se registran en `state["errors"]`.
4. Nunca importa componentes de infraestructura directamente — las dependencias se inyectan mediante funciones fábrica.
5. Está decorado con `@audit_node` para emitir eventos de auditoría automáticamente.

```python
def make_validate_customer_node(customer_repo: CustomerRepository, audit: AuditLogger):
    @audit_node("validate_customer_data", audit)
    def validate_customer_data(state: ToolsWorkflowState) -> dict:
        customer_id = state["input"].get("customer_id")
        if not customer_id:
            return {
                "errors": [WorkflowError(code="MISSING_REQUIRED_DATA", ...).dict()],
                "routing_signal": "missing_info"
            }
        customer = customer_repo.get_by_id(customer_id)
        if customer is None:
            return {
                "errors": [WorkflowError(code="CUSTOMER_NOT_FOUND", ...).dict()],
                "routing_signal": "missing_info"
            }
        return {"customer": customer.model_dump(), "routing_signal": None}
    return validate_customer_data
```

---

## 6. Diseño del Registro de Auditoría (Audit Trail)

Los eventos son escritos automáticamente de la siguiente forma:

| Origen | Mecanismo |
|---|---|
| WorkflowRunner | Llama a `audit.emit()` directamente para RUN_STARTED, RUN_COMPLETED, RUN_FAILED |
| Cada nodo | El decorador `@audit_node` emite NODE_STARTED + NODE_COMPLETED/FAILED |
| Cada herramienta | El wrapper `@track_tool_call` emite TOOL_CALLED |
| Nodo HITL | Llama a `audit.emit()` para HUMAN_REVIEW_REQUIRED |

`AuditLogger.emit()` escribe directamente en la tabla de la base de datos `workflow_events` en PostgreSQL. En entornos de producción, esto puede ser reemplazado de manera transparente por escrituras asíncronas o por un agente de envío de logs estructurados (por ejemplo, CloudWatch o Datadog).

---

## 7. Modelo de Intervención Humana (Human Handoff)

### Activación (Trigger)

Un nodo (por ejemplo, `check_compliance_policy`) evalúa condiciones y retorna:
```python
return {
    "routing_signal": "require_human_review",
    "human_review_request": HumanReviewRequest(
        run_id=state["run_id"],
        reason="high_risk_customer",
        required_role="risk_analyst",
        resume_payload_schema={"approved": "boolean", "notes": "string"},
        context={"risk_score": 85}
    ).model_dump()
}
```

### Pausa del Grafo

El grafo se compila con la instrucción `interrupt_before=["require_human_review"]`. Cuando la ejecución alcanza ese nodo, LangGraph guarda el checkpoint del estado actual e interrumpe de forma controlada la ejecución (la ejecución se detiene).

El runner detecta que el estado devuelto en `graph.get_state(config).next` no está vacío, y actualiza el estado a `WorkflowRun.status = waiting_for_human_review`.

### Flujo de Reanudación

```
POST /workflow-runs/{run_id}/resume
  { "approved": true, "reviewer_id": "analyst_1", "notes": "OK" }

→ WorkflowRunner.resume(run_id, payload):
    1. Carga el WorkflowRun de la DB y verifica que status == waiting_for_human_review
    2. Carga el grafo configurado con el mismo checkpointer PostgresSaver
    3. Actualiza el estado mediante graph.update_state(config, {"human_decision": payload, "routing_signal": ...})
    4. Cambia el estado a WorkflowRun.status = running
    5. Ejecuta graph.invoke(None, config)  # None indica reanudar desde el checkpoint persistido
    6. Actualiza el WorkflowRun a completado o fallido según finalice
```

---

## 8. Diseño de la Lambda Falsa (Fake Lambda)

```python
# ports/risk_service.py
class RiskScoringService(Protocol):
    def calculate(self, customer: Customer, context: dict | None) -> RiskResult: ...

# adapters/aws/fake_lambda.py
class FakeLambdaRiskScoringService:
    def calculate(self, customer: Customer, context: dict | None = None) -> RiskResult:
        ctx = context or {}
        if ctx.get("simulate_timeout"):
            raise RiskServiceTimeoutError(timeout_ms=3000)
        if ctx.get("simulate_error"):
            raise RiskServiceError("Lambda internal error")
        score = self._compute_score(customer)
        return RiskResult(
            customer_id=customer.customer_id,
            risk_score=score,
            risk_label=self._label(score),
            factors=self._factors(customer),
            computed_at=datetime.utcnow()
        )
```

**Reemplazo en producción**: Basta con implementar `BotoLambdaRiskScoringService` que llame a `boto3.client("lambda").invoke(...)` — requiriendo cero cambios en los nodos ni en el dominio.
