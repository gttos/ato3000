# Jules Prompt — Phase 1: Basic Stateful LangGraph Workflow

## Objective

Implement the first end-to-end workflow (`01_basic_stateful`) and the synchronous workflow runner. The user should be able to call `POST /workflow-runs` and get a response from a real LangGraph graph.

## Context

Phase 0 (skeleton) is complete. All base modules, config, and domain errors exist.

This phase introduces:
- LangGraph `StateGraph` with typed state
- Nodes: LLM-based (classify, extract) and deterministic (validate, generate)
- Conditional routing via `add_conditional_edges`
- Synchronous `WorkflowRunner`
- `WorkflowRunRepository` backed by PostgreSQL
- FastAPI endpoints: `POST /workflow-runs`, `GET /workflow-runs/{run_id}`
- Audit events: run_started, node_started/completed, run_completed/failed

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 1**:
- **Mandatory Files to Read**: `docs/architecture.md`, `docs/jules-prompts/01_basic_stateful_workflow.md`.
- **Secondary Reference Files**: `docs/requirements.md`, `docs/design.md`, `docs/json-contracts.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- **No external queue or worker** — runner is synchronous in this phase.
- **LLM is required** but must be swappable via `LLMGateway` port.
- Nodes must **not** raise exceptions — errors go into `state["errors"]`.
- Nodes must **not** import infrastructure directly.
- State is a `TypedDict` with `Annotated[list, operator.add]` for append-only fields.
- All LLM calls use structured output (Pydantic schema) via LangChain.

## Files to Create/Modify

```
app/api/routes.py                          # POST /workflow-runs, GET /workflow-runs/{id}
app/api/schemas.py                         # CreateRunRequest, WorkflowRunResponse
app/application/commands.py               # RunWorkflowCommand
app/application/workflow_runner.py        # WorkflowRunner.run_sync()
app/application/workflow_registry.py      # WorkflowRegistry {type → graph_factory}
app/infrastructure/db.py                  # SQLAlchemy engine, session, create_all
app/infrastructure/repositories.py       # WorkflowRunRepository (CRUD)
app/adapters/db/models.py                 # WorkflowRun ORM model, AuditEvent ORM model
app/adapters/llm/langchain_gateway.py    # LangChainLLMGateway
app/adapters/fake/fake_llm_gateway.py    # FakeLLMGateway (deterministic, for tests)
app/observability/audit.py               # AuditLogger.emit()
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

## Workflow 01 Design

### State

```python
# app/workflows/01_basic_stateful/state.py
import operator
from typing import Annotated, Any
from typing_extensions import TypedDict
from app.workflows.shared.base_state import BaseWorkflowState

class BasicWorkflowState(BaseWorkflowState):
    message: str                              # original user message
    intent: str | None                        # classified intent
    intent_confidence: float | None
    extracted_entities: dict[str, Any]        # entities from LLM
    validation_result: str | None             # "complete" | "missing_info"
    missing_fields: list[str]                 # which fields are missing
    routing_signal: str | None                # "complete" | "missing_info"
    response: str | None                      # final generated response
```

### Nodes

```python
# app/workflows/01_basic_stateful/nodes.py

def classify_intent(state: BasicWorkflowState) -> dict:
    """Call LLM to classify user intent. Returns intent + confidence."""

def extract_entities(state: BasicWorkflowState) -> dict:
    """Call LLM to extract structured entities from the message."""

def validate_data(state: BasicWorkflowState) -> dict:
    """Deterministic: check if required fields are present. No LLM."""

def ask_missing_info(state: BasicWorkflowState) -> dict:
    """Generate a response asking for missing data."""

def generate_response(state: BasicWorkflowState) -> dict:
    """Call LLM to generate final response given complete data."""
```

### Graph wiring

```python
# app/workflows/01_basic_stateful/graph.py
from langgraph.graph import StateGraph, START, END

def create_graph(llm_gateway, audit):
    graph = StateGraph(BasicWorkflowState)

    graph.add_node("classify_intent", make_classify_intent_node(llm_gateway, audit))
    graph.add_node("extract_entities", make_extract_entities_node(llm_gateway, audit))
    graph.add_node("validate_data", make_validate_data_node(audit))
    graph.add_node("ask_missing_info", make_ask_missing_info_node(llm_gateway, audit))
    graph.add_node("generate_response", make_generate_response_node(llm_gateway, audit))

    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", "extract_entities")
    graph.add_edge("extract_entities", "validate_data")
    graph.add_conditional_edges("validate_data", route_after_validation, {
        "missing_info": "ask_missing_info",
        "complete": "generate_response"
    })
    graph.add_edge("ask_missing_info", END)
    graph.add_edge("generate_response", END)

    return graph.compile()
```

### LLM Structured Output Examples

```python
# IntentClassification schema
class IntentClassification(BaseModel):
    intent: str                    # "credit_review" | "general_inquiry" | "complaint"
    confidence: float              # 0.0 - 1.0
    reasoning: str

# EntityExtraction schema
class EntityExtraction(BaseModel):
    customer_id: str | None = None
    action: str | None = None      # "increase_limit" | "check_status" | etc.
    amount: float | None = None
    missing_fields: list[str] = []
```

## WorkflowRunner (sync)

```python
class WorkflowRunner:
    def run_sync(self, command: RunWorkflowCommand) -> WorkflowRun:
        # 1. Create WorkflowRun record (status=running)
        # 2. Emit audit: workflow.run.started
        # 3. Get graph from registry
        # 4. Build initial state from command
        # 5. Invoke graph
        # 6. Update WorkflowRun (status=completed|failed, result)
        # 7. Emit audit: workflow.run.completed|failed
        # 8. Return WorkflowRun
```

## API Schemas

```python
# app/api/schemas.py

class CreateWorkflowRunRequest(BaseModel):
    workflow_type: str
    input: dict[str, Any]
    metadata: dict[str, Any] = {}

class WorkflowRunResponse(BaseModel):
    run_id: str
    workflow_type: str
    status: str
    correlation_id: str
    created_at: datetime
    result: dict | None = None
    errors: list[dict] = []
```

## DB Models

```python
# app/adapters/db/models.py

class WorkflowRunModel(Base):
    __tablename__ = "workflow_runs"
    run_id: str (PK)
    correlation_id: str
    workflow_type: str
    status: str
    input: str (JSON)
    result: str | None (JSON)
    errors: str (JSON array)
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None

class WorkflowEventModel(Base):
    __tablename__ = "workflow_events"
    event_id: str (PK)
    run_id: str (FK)
    correlation_id: str
    workflow_type: str
    node: str | None
    event_type: str
    status: str | None
    timestamp: datetime
    duration_ms: int | None
    metadata: str (JSON)
```

## Acceptance Criteria

- [ ] `POST /workflow-runs` with `workflow_type: "basic_stateful"` returns 200 with valid schema
- [ ] `GET /workflow-runs/{run_id}` returns current run status
- [ ] Workflow routes to `ask_missing_info` when `customer_id` is not in message
- [ ] Workflow routes to `generate_response` when message has complete data
- [ ] `workflow_events` table has all 8+ expected events after a run
- [ ] All tests pass (unit + integration + e2e)
- [ ] FakeLLMGateway is used in tests (no real OpenAI calls)

## Tests Expected

### Unit — nodes

```python
# tests/unit/workflows/01_basic_stateful/test_nodes.py

def test_classify_intent_returns_intent():
    ...

def test_classify_intent_on_llm_failure_populates_errors():
    # Use BrokenLLMGateway that raises LLMInvalidJSONError
    ...

def test_validate_data_complete_when_all_fields_present():
    ...

def test_validate_data_missing_info_when_customer_id_absent():
    ...

def test_generate_response_returns_string():
    ...
```

### Integration — API

```python
# tests/integration/api/test_workflow_run_routes.py

def test_post_workflow_run_returns_201():
    ...

def test_get_workflow_run_returns_run():
    ...

def test_post_workflow_run_invalid_schema_returns_422():
    ...

def test_get_nonexistent_run_returns_404():
    ...
```

### E2E

```python
# tests/e2e/test_workflow_01_basic_stateful.py

def test_happy_path_with_complete_message():
    ...

def test_missing_info_path():
    ...

def test_audit_events_are_recorded():
    ...
```

## Documentation to Update

- `app/workflows/01_basic_stateful/README.md`: explain nodes, state, routing, how to test.
- `docs/implementation-plan.md`: mark Phase 1 as complete.
