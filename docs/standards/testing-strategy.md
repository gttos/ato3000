# Ato3000 — Estrategia de Pruebas

## 1. Filosofía

- **Cero LLMs reales en las pruebas**: todos los adaptadores de LLM se reemplazan por fakes deterministas controlados.
- **Sin base de datos real en pruebas unitarias**: se utilizan repositorios falsos (fakes) en memoria para velocidad e independencia.
- **Sin llamadas de red externas**: todos los servicios de infraestructura externos se conectan mediante adaptadores de simulación local (fakes).
- **Pruebas rápidas, enfocadas e independientes**: cada módulo de pruebas cubre una única responsabilidad.
- **Las pruebas E2E invocan el WorkflowRunner completo** pero dirigidas contra una base de datos de pruebas PostgreSQL en contenedor y adaptadores fake.

---

## 2. Pirámide de Pruebas

```
                    ┌─────────┐
                    │   E2E   │  ← Workflow completo mediante WorkflowRunner
                   ┌┴─────────┴┐
                   │Integración│  ← Adaptadores DB, Lambda falsa, rutas de API
                  ┌┴───────────┴┐
                  │  Unitarias  │  ← Políticas, nodos del grafo, herramientas, enrutamiento
                  └─────────────┘
```

---

## 3. Pruebas Unitarias

### 3.1 Políticas del Dominio

```
tests/unit/domain/test_credit_policy.py
tests/unit/domain/test_compliance_policy.py
```

**Qué probar:**
- La política retorna el resultado `PolicyResult` esperado para entradas válidas.
- La política rechaza entradas inválidas con sus códigos de error correspondientes.
- Casos límite: ingresos cero, deuda negativa, crédito máximo.
- Cero dependencias de base de datos, LLM o servicios HTTP externos.

```python
def test_credit_policy_rejects_high_debt_ratio():
    customer = Customer(monthly_income=1000, current_debt=900, ...)
    result = CreditPolicy.evaluate(customer, risk_result=RiskResult(score=75))
    assert result.approved is False
    assert result.reason == "DEBT_RATIO_EXCEEDED"
```

### 3.2 Nodos del Workflow

```
tests/unit/workflows/01_basic_stateful/test_nodes.py
tests/unit/workflows/02_tools_and_lambdas/test_nodes.py
tests/unit/workflows/03_supervisor_multiagent/test_nodes.py
```

**Qué probar:**
- El nodo retorna la actualización parcial de estado correcta para una entrada dada.
- El nodo rellena la lista de `errors` de forma esperada al fallar.
- El nodo configura el `routing_signal` correcto según el flujo del grafo.
- El nodo gestiona excepciones internamente de forma robusta sin provocar caídas en el hilo.

```python
def test_validate_customer_node_missing_customer():
    fake_repo = FakeCustomerRepository(customers={})
    node = make_validate_customer_node(repo=fake_repo)
    state = make_test_state(input={"customer_id": "UNKNOWN"})

    result = node(state)

    assert result["routing_signal"] == "missing_info"
    assert result["errors"][0]["code"] == "CUSTOMER_NOT_FOUND"
```

### 3.3 Herramientas (Tools)

```
tests/unit/tools/test_customer_tool.py
tests/unit/tools/test_risk_tool.py
tests/unit/tools/test_compliance_tool.py
tests/unit/tools/test_audit_tool.py
```

**Qué probar:**
- La herramienta retorna la salida estructurada correcta para entradas válidas.
- La herramienta lanza `ToolException` con el modelo de error correspondiente al fallar.
- La herramienta transmite los argumentos exactos al puerto subyacente.

### 3.4 Lógica de Enrutamiento

```
tests/unit/workflows/shared/test_routing.py
```

**Qué probar:**
- `route_after_validation()` retorna "missing_info" si el cliente no es encontrado.
- `route_after_risk()` retorna "require_human_review" cuando la puntuación de riesgo es > 80.
- `route_after_risk()` retorna "approved" cuando la puntuación es <= 80.
- Validar que todas las funciones de enrutamiento son funciones puras (sin efectos secundarios).

```python
def test_route_after_risk_high_score():
    state = {"risk_score": 85, "errors": []}
    result = route_after_risk(state)
    assert result == "require_human_review"
```

### 3.5 Adaptador de Lambda Falsa (Fake Lambda)

```
tests/unit/adapters/test_fake_lambda.py
```

**Qué probar:**
- Retorna un `RiskResult` válido para un cliente estándar.
- Lanza `RiskServiceTimeoutError` cuando se inyecta `simulate_timeout=True`.
- Lanza `RiskServiceError` cuando se inyecta `simulate_error=True`.
- Retorna calificaciones de riesgo deterministas basadas en los atributos conocidos del cliente de pruebas.

---

## 4. Pruebas de Integración

### 4.1 Adaptadores de Base de Datos

```
tests/integration/adapters/test_customer_repository.py
tests/integration/adapters/test_workflow_run_repository.py
tests/integration/adapters/test_audit_event_repository.py
```

**Qué probar:**
- `CustomerRepository.get_by_id()` obtiene y mapea correctamente la entidad de PostgreSQL.
- `WorkflowRunRepository.create()` persiste y retorna un workflow run nuevo en DB.
- `WorkflowRunRepository.update_status()` cambia el estado en base de datos correctamente.
- `AuditEventRepository.list_by_run()` retorna todos los eventos ordenados cronológicamente.
- Se ejecuta contra una base de datos PostgreSQL de pruebas contenedorizada de forma aislada.

```python
@pytest.fixture
def db_session():
    # Usar la base de datos de pruebas de Postgres contenedorizada
    engine = create_engine("postgresql://postgres:postgres@db:5432/ato3000_test")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session

def test_create_workflow_run(db_session):
    repo = PostgreSQLWorkflowRunRepository(db_session)
    run = repo.create(run_id="test_run", workflow_type="basic_stateful", ...)
    fetched = repo.get_by_id("test_run")
    assert fetched.workflow_type == "basic_stateful"
```

### 4.2 Rutas de la API (Endpoints)

```
tests/integration/api/test_workflow_run_routes.py
```

**Qué probar (usando `TestClient` de FastAPI):**
- `POST /workflow-runs` retorna 202 con el esquema de respuesta correcto.
- `GET /workflow-runs/{run_id}` retorna los detalles de la ejecución de forma íntegra.
- `GET /workflow-runs/{run_id}/events` retorna la línea de tiempo de eventos ordenada de auditoría.
- `POST /workflow-runs/{run_id}/resume` cambia el estado del workflow a "running" e inicia la continuación.
- Retorna 404 al consultar un run_id inexistente.
- Retorna 422 si el esquema de entrada de la petición es inválido.
- Retorna 409 al intentar reanudar un workflow que no se encuentra en estado de revisión humana pausado.

### 4.3 WorkflowRunner (Ruta Síncrona)

```
tests/integration/application/test_workflow_runner.py
```

**Qué probar:**
- `WorkflowRunner.run_sync()` completa satisfactoriamente una ejecución válida.
- `WorkflowRunner.run_sync()` escribe correctamente los eventos iniciales y finales de auditoría en base de datos.
- `WorkflowRunner.run_sync()` maneja con gracia y sin caídas los errores de ejecución en nodos.

---

## 5. Pruebas de Extremo a Extremo (E2E)

```
tests/e2e/test_workflow_01_basic_stateful.py
tests/e2e/test_workflow_02_tools_and_lambdas.py
tests/e2e/test_workflow_03_supervisor_multiagent.py
tests/e2e/test_hitl_flow.py
```

### E2E: Ruta Feliz del Workflow 02

```python
def test_workflow_02_happy_path(runner, test_db):
    cmd = RunWorkflowCommand(
        workflow_type="tools_and_lambdas",
        input={"customer_id": "C123", "message": "Ampliar línea de crédito"}
    )
    result = runner.run_sync(cmd)
    assert result.status == WorkflowStatus.COMPLETED
    assert result.result["decision"] == "approved"
    events = test_db.get_events(result.run_id)
    assert any(e.event_type == "workflow.run.completed" for e in events)
```

### E2E: Flujo de Intervención Humana (HITL)

```python
def test_hitl_pause_and_resume(runner, test_db):
    # Usar un cliente que dispare alto riesgo (score > 80)
    cmd = RunWorkflowCommand(
        workflow_type="tools_and_lambdas",
        input={"customer_id": "HIGH_RISK_C", "message": "Solicito crédito"}
    )
    result = runner.run_sync(cmd)

    # Debe pausarse y esperar intervención humana
    assert result.status == WorkflowStatus.WAITING_FOR_HUMAN_REVIEW
    events = test_db.get_events(result.run_id)
    assert any(e.event_type == "workflow.human_review_required" for e in events)

    # Reanudar con aprobación
    resume_result = runner.resume(result.run_id, {"approved": True, "reviewer_id": "analyst_1", "notes": "OK"})
    assert resume_result.status == WorkflowStatus.COMPLETED
```

### E2E: Fallo de Lambda Falsa + Reintento

```python
def test_risk_lambda_timeout_then_success(runner):
    # La primera llamada simula timeout, la segunda tiene éxito
    cmd = RunWorkflowCommand(
        workflow_type="tools_and_lambdas",
        input={"customer_id": "TIMEOUT_C", "message": "Crédito"}
    )
    result = runner.run_sync(cmd)
    assert result.status == WorkflowStatus.COMPLETED
    events = test_db.get_events(result.run_id)
    timeout_events = [e for e in events if "RISK_SERVICE_TIMEOUT" in str(e.metadata)]
    assert len(timeout_events) == 1  # Se realizó exactamente un reintento antes de completar
```

---

## 6. Pruebas de LLM (LLM Testing)

Jamás llames a una API de LLM real en la suite de pruebas. Utiliza un gateway falso:

```python
class FakeLLMGateway:
    def classify_intent(self, text: str) -> IntentClassification:
        return IntentClassification(intent="credit_review", confidence=0.95)

    def extract_entities(self, text: str, schema: type[T]) -> T:
        return schema(customer_id="C123", action="increase_credit")

    def generate_summary(self, context: dict) -> str:
        return "Resumen simulado para pruebas."
```

Prueba la gestión de fallos de formato o respuestas del LLM con:

```python
class BrokenLLMGateway:
    def classify_intent(self, text: str) -> IntentClassification:
        raise LLMInvalidJSONError("JSON malformado simulado del LLM")
```

Prueba que los nodos correspondientes capturan `LLMInvalidJSONError`, registran los errores en el estado de forma auditable y ejecutan correctamente el enrutamiento de fallback.

---

## 7. Fixtures de Pruebas

```
tests/
├── conftest.py           # Fixtures compartidas: DB de test, fakes, runner
├── fixtures/
│   ├── customers.py      # Datos de cliente de muestra
│   ├── workflow_runs.py  # Modelos de muestra de WorkflowRun
│   └── states.py         # Auxiliares para construir estados TypedDict de test
```

- `fake_customer_repo`: repositorio de clientes en memoria precargado con datos de prueba.
- `fake_llm`: gateway de LLM simulado con respuestas configurables de test.
- `fake_lambda`: simulador de AWS Lambda con modos de fallo controlados configurables.
- `test_db`: sesión de PostgreSQL de test apuntando a la base de datos de pruebas limpia.
- `test_runner`: ejecutor WorkflowRunner configurado e inyectado con todos los adaptadores fakes.

---

## 8. Objetivos de Cobertura de Código (Coverage)

| Capa | Cobertura Objetivo |
|---|---|
| domain/policies | 100% |
| workflows/nodes | 90%+ |
| workflows/routing | 100% |
| tools | 90%+ |
| adapters/db | 80%+ |
| adapters/aws (fake) | 90%+ |
| application/runner | 80%+ |
| api/routes | 80%+ |
| workers | 70%+ |

---

## 9. Ejecución de Pruebas

```bash
# Ejecutar todas las pruebas (dentro del contenedor de la api de docker)
docker-compose exec api pytest tests/ -v

# Ejecutar únicamente pruebas unitarias (muy rápidas)
docker-compose exec api pytest tests/unit/ -v

# Ejecutar únicamente pruebas de integración
docker-compose exec api pytest tests/integration/ -v

# Ejecutar únicamente pruebas de extremo a extremo (E2E)
docker-compose exec api pytest tests/e2e/ -v

# Ejecutar suite con reporte de cobertura de código
docker-compose exec api pytest tests/ --cov=app --cov-report=html

# Ejecutar un archivo de prueba unitaria específico
docker-compose exec api pytest tests/unit/domain/test_credit_policy.py -v
```
