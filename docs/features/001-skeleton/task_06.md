# Jules Prompt — Phase 6: Observability, Tests, and Production Notes

## Objective

Harden observability across all workflows, complete the test suite, and document the gap between this lab and a production system. After this phase, every node emits structured events automatically, coverage is ≥ 80%, and `docs/production-notes.md` documents what would need to change for a real deployment.

## Context

Phases 0–5 are complete. All three workflows run, queue and worker are operational, HITL works with checkpointing. Audit events are written manually in each node. This phase makes observability systematic and completes the test suite.

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 6**:
- **Mandatory Files to Read**: `docs/testing-strategy.md`, `docs/jules-prompts/06_observability_tests.md`.
- **Secondary Reference Files**: `docs/design.md`, `docs/architecture.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## What This Phase Adds

1. **`@audit_node` decorator**: automatically wraps any node function to emit `NODE_STARTED` + `NODE_COMPLETED/FAILED` events.
2. **`@track_tool_call` wrapper**: automatically records `TOOL_CALLED` events with input/output/duration.
3. **Structured logging**: correlation ID propagated through all log entries.
4. **Basic metrics**: per-node duration, per-workflow run count, HITL rate.
5. **Complete test coverage**: fill any gaps in unit/integration/e2e tests.
6. **Production notes**: honest documentation of what's missing.

## Files to Create/Modify

```
app/observability/audit.py              # @audit_node decorator + AuditLogger
app/observability/metrics.py            # NodeMetrics, WorkflowMetrics
app/observability/tracing.py            # Correlation ID context var, log enrichment
app/infrastructure/logging.py          # Enrich structlog with correlation_id
app/workflows/01_basic_stateful/nodes.py    # Apply @audit_node to all nodes
app/workflows/02_tools_and_lambdas/nodes.py  # Apply @audit_node to all nodes
app/workflows/03_supervisor_multiagent/agents.py  # Apply @audit_node to all agents
app/tools/customer_tool.py              # Apply @track_tool_call
app/tools/risk_tool.py                  # Apply @track_tool_call
app/tools/compliance_tool.py           # Apply @track_tool_call
app/tools/audit_tool.py                # Apply @track_tool_call
docs/production-notes.md
tests/                                  # Fill all coverage gaps
```

## @audit_node Decorator

```python
# app/observability/audit.py

import functools
import time
from app.observability.audit import AuditLogger
from app.domain.shared.errors import WorkflowEventType

def audit_node(node_name: str, audit_logger: AuditLogger):
    """Decorator factory that wraps a LangGraph node function with audit events."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(state: dict, *args, **kwargs):
            run_id = state.get("run_id", "unknown")
            correlation_id = state.get("correlation_id", "unknown")

            audit_logger.emit(
                event_type=WorkflowEventType.NODE_STARTED,
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=state.get("workflow_type", "unknown"),
                node=node_name,
            )

            start_ns = time.perf_counter_ns()
            try:
                result = fn(state, *args, **kwargs)
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000

                audit_logger.emit(
                    event_type=WorkflowEventType.NODE_COMPLETED,
                    run_id=run_id,
                    correlation_id=correlation_id,
                    workflow_type=state.get("workflow_type", "unknown"),
                    node=node_name,
                    status="success",
                    duration_ms=duration_ms,
                )
                return result

            except Exception as exc:
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                audit_logger.emit(
                    event_type=WorkflowEventType.NODE_FAILED,
                    run_id=run_id,
                    correlation_id=correlation_id,
                    workflow_type=state.get("workflow_type", "unknown"),
                    node=node_name,
                    status="failure",
                    duration_ms=duration_ms,
                    metadata={"error": str(exc)},
                )
                raise

        return wrapper
    return decorator
```

## Usage in Node Factories

```python
# app/workflows/02_tools_and_lambdas/nodes.py

def make_load_customer_node(customer_repo, audit_logger):
    @audit_node("load_customer", audit_logger)
    def load_customer(state: ToolsWorkflowState) -> dict:
        # ... node logic ...
        pass
    return load_customer
```

## @track_tool_call Wrapper

```python
# app/observability/audit.py

def track_tool_call(tool_name: str, audit_logger: AuditLogger):
    """Wraps a tool call function to emit TOOL_CALLED event."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            start_ns = time.perf_counter_ns()
            try:
                result = fn(*args, **kwargs)
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                audit_logger.emit(
                    event_type=WorkflowEventType.TOOL_CALLED,
                    node=None,
                    status="success",
                    duration_ms=duration_ms,
                    metadata={"tool": tool_name, "output_type": type(result).__name__}
                )
                return result
            except Exception as exc:
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                audit_logger.emit(
                    event_type=WorkflowEventType.TOOL_CALLED,
                    node=None,
                    status="failure",
                    duration_ms=duration_ms,
                    metadata={"tool": tool_name, "error": str(exc)}
                )
                raise
        return wrapper
    return decorator
```

## Metrics

```python
# app/observability/metrics.py

from collections import defaultdict
import threading

class WorkflowMetrics:
    """Thread-safe in-memory metrics. Replace with Prometheus in production."""

    def __init__(self):
        self._lock = threading.Lock()
        self._run_counts: dict[str, int] = defaultdict(int)        # workflow_type → count
        self._node_durations: dict[str, list[int]] = defaultdict(list)  # node → [ms]
        self._hitl_count: int = 0
        self._error_count: int = 0

    def record_run(self, workflow_type: str) -> None: ...
    def record_node_duration(self, node: str, duration_ms: int) -> None: ...
    def record_hitl(self) -> None: ...
    def record_error(self) -> None: ...

    def summary(self) -> dict:
        """Returns a dict suitable for a /metrics endpoint."""
        ...

metrics = WorkflowMetrics()
```

## Structured Logging with Correlation ID

```python
# app/observability/tracing.py

import contextvars
import structlog

_correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="unknown"
)

def set_correlation_id(cid: str) -> None:
    _correlation_id.set(cid)

def get_correlation_id() -> str:
    return _correlation_id.get()

def add_correlation_id(logger, method, event_dict):
    """structlog processor: inject correlation_id into every log entry."""
    event_dict["correlation_id"] = get_correlation_id()
    return event_dict
```

## Test Coverage Targets

After this phase, ensure coverage ≥ 80% for:

```
app/domain/                      → 100%
app/workflows/*/nodes.py         → 90%+
app/workflows/*/routing          → 100%
app/tools/                       → 90%+
app/adapters/db/                 → 80%+
app/adapters/aws/fake_lambda.py  → 90%+
app/application/                 → 80%+
app/api/                         → 80%+
app/workers/                     → 70%+
app/observability/               → 80%+
```

Run coverage report:

```bash
pytest tests/ --cov=app --cov-report=html --cov-fail-under=80
```

## Production Notes Document

Create `docs/production-notes.md` with the following sections:

### What works in the lab

- LangGraph stateful workflows (sync and async)
- Fake Lambda behind port/adapter
- DB-backed queue and polling worker inside Docker Compose
- PostgresSaver checkpointing with HITL (in Docker)
- Structured audit trail
- Complete containerized test coverage

### What needs to change for production

| Concern | Lab | Production |
|---|---|---|
| Queue | DB table + polling in PostgreSQL | AWS SQS or Redis + Celery |
| Worker | Single-process polling in Docker | ECS task or Lambda consumer |
| Checkpointer | PostgresSaver | PostgresSaver (RDS) or DynamoDB |
| Database | PostgreSQL in Docker | RDS PostgreSQL |
| LLM | OpenAI direct | API Gateway + rate limiting + caching |
| Lambda | Fake Python function | boto3.invoke() + VPC + IAM |
| Logging | structlog to stdout | CloudWatch / Datadog |
| Metrics | In-memory | Prometheus + Grafana or CloudWatch |
| Auth | None | JWT/OAuth2 on API, IAM on Lambda |
| Secrets | .env file | AWS Secrets Manager / Parameter Store |
| HITL notification | Polling GET | SNS + email/Slack webhook |
| Concurrency | Single worker | Multiple workers with SQS visibility timeout |
| Error recovery | In-process retry | Dead-letter queue (DLQ) |

### Paths to AWS

```
WorkflowJobQueue (DB table)
  → AWS SQS queue

WorkflowWorker (polling loop)
  → AWS Lambda triggered by SQS, or ECS Fargate worker

FakeLambdaRiskScoringService
  → BotoLambdaRiskScoringService (boto3.invoke())

PostgresSaver checkpointer
  → LangGraph RDS PostgresSaver or custom DynamoDB saver

PostgreSQL database in Docker
  → Amazon RDS PostgreSQL

POST /workflow-runs
  → API Gateway → Lambda (FastAPI via Mangum adapter)
```

## Acceptance Criteria

- [ ] Every node in all 3 workflows emits structured audit events via `@audit_node`
- [ ] Every tool call emits `TOOL_CALLED` event via `@track_tool_call`
- [ ] `GET /workflow-runs/{run_id}/events` returns full ordered timeline for all workflows
- [ ] Correlation ID appears in all log entries for a given run
- [ ] `pytest --cov=app --cov-fail-under=80` passes
- [ ] `docs/production-notes.md` is complete and honest
- [ ] No skipped or incomplete tests

## Documentation to Update

- `docs/implementation-plan.md`: mark Phase 6 as complete.
- `README.md`: add section on observability and running tests with coverage.
