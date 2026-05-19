# Jules Prompt — Phase 4: Checkpointing + Human-in-the-Loop

## Objective

Implement real LangGraph checkpointing and the full human-in-the-loop pause/resume flow. After this phase, a high-risk workflow pauses mid-execution, persists its state, and resumes when a human approves via API.

## Context

Phases 0–3 are complete. Workflow 02 routes to `require_human_review` but does not truly pause — it just sets a status flag and exits. This phase makes the pause real.

This phase introduces:
- A persistent `PostgresSaver` checkpointer wired into the graph compilation
- `interrupt_before=["require_human_review"]` to pause the graph at that node
- `WorkflowRunner.resume()`: updates state with human decision, re-invokes graph
- `POST /workflow-runs/{run_id}/resume` endpoint
- `GET /workflow-runs/{run_id}/events` endpoint

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 4**:
- **Mandatory Files to Read**: `docs/design.md`, `docs/jules-prompts/04_checkpointing_hitl.md`.
- **Secondary Reference Files**: `docs/architecture.md`, `docs/json-contracts.md`, `docs/alternatives.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- Use **LangGraph's PostgreSQL checkpointer** (`PostgresSaver` from `langgraph.checkpoint.postgres`).
- The `thread_id` for the checkpointer MUST equal the `run_id`.
- The graph must be compiled with `interrupt_before=["require_human_review"]`.
- Resume must use `app.update_state()` to inject human decision, then re-invoke with `None` input.
- Do not change the graph structure — only add checkpointer and interrupt configuration.
- `POST /resume` must return 409 if the run is not in `waiting_for_human_review` status.

## Files to Create/Modify

```
app/infrastructure/checkpointer.py          # PostgresSaver factory
app/application/workflow_runner.py         # + resume() method, compile with checkpointer
app/api/routes.py                           # + POST /{run_id}/resume, GET /{run_id}/events
app/api/schemas.py                          # ResumeWorkflowRunRequest, ResumeResponse
app/application/commands.py               # ResumeWorkflowCommand
app/infrastructure/repositories.py        # + AuditEventRepository.list_by_run()
app/workflows/02_tools_and_lambdas/graph.py # Add checkpointer + interrupt_before
tests/e2e/test_hitl_flow.py
```

## Checkpointer Setup

```python
# app/infrastructure/checkpointer.py
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

def create_checkpointer(checkpoint_url: str) -> PostgresSaver:
    """Create a persistent PostgresSaver for LangGraph checkpointing."""
    pool = ConnectionPool(conninfo=checkpoint_url, max_size=10)
    return PostgresSaver(pool)
```

## Graph Compilation with Checkpointer

```python
# app/workflows/02_tools_and_lambdas/graph.py

def create_graph(dependencies: WorkflowDependencies) -> CompiledStateGraph:
    graph = StateGraph(ToolsWorkflowState)
    # ... add nodes and edges ...

    return graph.compile(
        checkpointer=dependencies.checkpointer,
        interrupt_before=["require_human_review"]
    )
```

## WorkflowRunner.run_sync() — Updated

```python
def run_sync(self, command: RunWorkflowCommand, run_id: str | None = None) -> WorkflowRun:
    run_id = run_id or str(uuid4())
    config = {"configurable": {"thread_id": run_id}}

    # Build and invoke graph
    graph = self.registry.get_graph(command.workflow_type, self.deps)
    initial_state = self._build_initial_state(command, run_id)

    result = graph.invoke(initial_state, config)

    # Check if graph paused (interrupt hit)
    state_snapshot = graph.get_state(config)
    if state_snapshot.next:  # graph has pending nodes = it was interrupted
        self.run_repo.update_status(run_id, WorkflowStatus.WAITING_FOR_HUMAN_REVIEW)
        self.audit.emit(WorkflowEventType.HUMAN_REVIEW_REQUIRED, run_id=run_id, ...)
        return self.run_repo.get(run_id)

    # Normal completion
    self.run_repo.update(run_id, status=COMPLETED, result=result.get("response"))
    return self.run_repo.get(run_id)
```

## WorkflowRunner.resume()

```python
def resume(self, run_id: str, payload: dict) -> WorkflowRun:
    run = self.run_repo.get(run_id)
    if run.status != WorkflowStatus.WAITING_FOR_HUMAN_REVIEW:
        raise WorkflowNotPausedError(f"Run {run_id} is not waiting for human review")

    config = {"configurable": {"thread_id": run_id}}
    graph = self.registry.get_graph(run.workflow_type, self.deps)

    # Inject human decision into the checkpoint state
    graph.update_state(config, {
        "human_decision": payload,
        "routing_signal": "human_approved" if payload.get("approved") else "human_rejected"
    })

    self.run_repo.update_status(run_id, WorkflowStatus.RUNNING)
    self.audit.emit(WorkflowEventType.RUN_STARTED, run_id=run_id, metadata={"resumed": True})

    # Re-invoke from checkpoint (None input = resume from interrupt)
    result = graph.invoke(None, config)

    final_status = WorkflowStatus.COMPLETED
    self.run_repo.update(run_id, status=final_status, result=result.get("response"))
    self.audit.emit(WorkflowEventType.RUN_COMPLETED, run_id=run_id)
    return self.run_repo.get(run_id)
```

## require_human_review Node

```python
def require_human_review(state: ToolsWorkflowState) -> dict:
    """This node is never actually executed — the graph pauses BEFORE it.
    If it is executed (after resume), it reads the human decision from state."""
    human_decision = state.get("human_decision", {})
    if human_decision.get("approved"):
        return {"routing_signal": "human_approved"}
    return {"routing_signal": "human_rejected"}
```

## Updated Graph Routing After HITL

```
check_compliance →
  [approved]              → generate_manager_summary → END
  [rejected]              → generate_rejection_summary → END
  [require_human_review]  → require_human_review (INTERRUPTED HERE) →
    [human_approved]      → generate_manager_summary → END
    [human_rejected]      → generate_rejection_summary → END
```

## API Endpoints

### POST /workflow-runs/{run_id}/resume

```python
@router.post("/workflow-runs/{run_id}/resume", response_model=ResumeResponse)
async def resume_workflow_run(run_id: str, request: ResumeWorkflowRunRequest):
    # Returns 409 if not in waiting_for_human_review
    # Returns 404 if run not found
    run = runner.resume(run_id, request.model_dump())
    return ResumeResponse(run_id=run_id, status=run.status, resumed_at=datetime.utcnow())

class ResumeWorkflowRunRequest(BaseModel):
    approved: bool
    reviewer_id: str
    notes: str = ""
    override_risk_score: int | None = None

class ResumeResponse(BaseModel):
    run_id: str
    status: str
    message: str = "Workflow resumed"
    resumed_at: datetime
```

### GET /workflow-runs/{run_id}/events

```python
@router.get("/workflow-runs/{run_id}/events", response_model=WorkflowEventsResponse)
async def get_workflow_events(run_id: str):
    events = audit_repo.list_by_run(run_id)
    return WorkflowEventsResponse(run_id=run_id, total=len(events), events=events)
```

## Acceptance Criteria

- [ ] Workflow 02 with `customer_id: "C003"` (high-risk) pauses with `status: "waiting_for_human_review"`
- [ ] `GET /workflow-runs/{run_id}` shows `waiting_for_human_review`
- [ ] `POST /workflow-runs/{run_id}/resume` with `approved: true` resumes and completes
- [ ] `POST /workflow-runs/{run_id}/resume` with `approved: false` routes to rejection
- [ ] `POST /resume` on a non-paused run returns 409
- [ ] Checkpoint is preserved across process restart (PostgresSaver is persistent)
- [ ] `GET /workflow-runs/{run_id}/events` includes `human_review_required` event
- [ ] All tests pass

## Tests Expected

```python
# tests/e2e/test_hitl_flow.py

def test_high_risk_customer_pauses_workflow():
    result = runner.run_sync(high_risk_command)
    assert result.status == WorkflowStatus.WAITING_FOR_HUMAN_REVIEW

def test_resume_with_approval_completes_workflow():
    run = runner.run_sync(high_risk_command)
    resumed = runner.resume(run.run_id, {"approved": True, "reviewer_id": "analyst_1", "notes": "OK"})
    assert resumed.status == WorkflowStatus.COMPLETED

def test_resume_with_rejection_routes_to_rejection():
    run = runner.run_sync(high_risk_command)
    resumed = runner.resume(run.run_id, {"approved": False, "reviewer_id": "analyst_1", "notes": "Denied"})
    assert resumed.status == WorkflowStatus.COMPLETED
    assert resumed.result["decision"] == "rejected"

def test_resume_non_paused_run_raises_error():
    run = runner.run_sync(low_risk_command)  # completes normally
    with pytest.raises(WorkflowNotPausedError):
        runner.resume(run.run_id, {"approved": True, ...})

def test_hitl_events_in_audit_trail():
    run = runner.run_sync(high_risk_command)
    events = audit_repo.list_by_run(run.run_id)
    event_types = [e.event_type for e in events]
    assert "workflow.human_review_required" in event_types

def test_checkpoint_survives_process_restart(tmp_path):
    # Simulate process restart by creating a new runner with same DB
    ...
```

## Documentation to Update

- `docs/implementation-plan.md`: mark Phase 4 as complete.
- `app/workflows/02_tools_and_lambdas/README.md`: add HITL section.
