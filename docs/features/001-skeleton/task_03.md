# Jules Prompt — Phase 3: Async Queue + Worker

## Objective

Decouple workflow execution from the HTTP request by adding a DB-backed job queue and a polling worker. After this phase, `POST /workflow-runs` returns `{status: "queued"}` immediately, and a background worker processes the job.

## Context

Phases 0, 1, and 2 are complete. The synchronous `WorkflowRunner.run_sync()` works correctly.

This phase introduces:
- `WorkflowJob` ORM model (the queue table)
- `WorkflowJobQueue`: enqueue, dequeue, mark done/failed
- `WorkflowWorker`: polling loop that dequeues and executes jobs
- `WorkflowRunner.enqueue()`: creates run + enqueues job, returns immediately
- API update: `POST /workflow-runs` now uses enqueue path (returns 202)
- Worker startup integrated into FastAPI lifespan or as standalone script

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 3**:
- **Mandatory Files to Read**: `docs/design.md`, `docs/jules-prompts/03_async_queue_worker.md`.
- **Secondary Reference Files**: `docs/architecture.md`, `docs/alternatives.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- Queue is implemented as a **DB table** (not Redis, not in-memory).
- Worker uses **polling** (SELECT + UPDATE, not pub/sub).
- Worker must handle concurrent execution safely using PostgreSQL's native `SELECT FOR UPDATE SKIP LOCKED` to allow multiple concurrent worker containers.
- Worker retries up to `settings.worker_max_attempts` times.
- Worker must be startable as a standalone script: `python -m app.workers.workflow_worker`.
- Do not break the synchronous `run_sync()` path — keep it for tests and CLI.

## Files to Create/Modify

```
app/infrastructure/queue.py              # WorkflowJob ORM model + WorkflowJobQueue class
app/workers/workflow_worker.py           # WorkflowWorker: poll → execute → persist
app/application/workflow_runner.py      # + enqueue() method
app/api/routes.py                        # POST now returns 202 (queued)
app/api/schemas.py                       # WorkflowRunQueuedResponse (202 body)
app/main.py                              # Optional: start worker thread in lifespan
tests/integration/test_queue.py
tests/integration/test_worker.py
```

## Queue Table Schema

```python
# app/infrastructure/queue.py

class WorkflowJobModel(Base):
    __tablename__ = "workflow_jobs"

    job_id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    workflow_type: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, default="pending")
    # pending | processing | done | failed | skipped
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    payload: Mapped[str] = mapped_column(Text)  # JSON: RunWorkflowCommand
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    visible_after: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Used for retry delay: worker skips jobs where visible_after > now
```

## WorkflowJobQueue

```python
class WorkflowJobQueue:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def enqueue(self, run_id: str, command: RunWorkflowCommand) -> str:
        """Insert a new job. Returns job_id."""

        """Claim the next pending job (atomic: select + update to processing).
        Returns None if queue is empty.
        Must use SELECT FOR UPDATE SKIP LOCKED to support concurrent worker processes."""

    def mark_done(self, job_id: str) -> None: ...

    def mark_failed(self, job_id: str, error: str, retry_after_seconds: int = 30) -> None:
        """Increment attempts. If attempts >= max_attempts: status=failed.
        Otherwise: status=pending, visible_after=now+retry_after_seconds."""

    def get_pending_count(self) -> int: ...
```

## WorkflowWorker

```python
# app/workers/workflow_worker.py

class WorkflowWorker:
    def __init__(self, queue: WorkflowJobQueue, runner: WorkflowRunner, poll_interval: float = 2.0):
        self.queue = queue
        self.runner = runner
        self.poll_interval = poll_interval
        self._running = False

    def start(self) -> None:
        """Start the polling loop (blocking)."""
        self._running = True
        logger.info("WorkflowWorker started", poll_interval=self.poll_interval)
        while self._running:
            try:
                job = self.queue.dequeue()
                if job:
                    self._process_job(job)
                else:
                    time.sleep(self.poll_interval)
            except Exception as e:
                logger.error("Worker loop error", error=str(e))
                time.sleep(self.poll_interval)

    def stop(self) -> None:
        self._running = False

    def _process_job(self, job: WorkflowJobModel) -> None:
        """Execute one job. Handle errors and retry logic."""
        try:
            command = RunWorkflowCommand(**json.loads(job.payload))
            self.runner.run_sync(command, run_id=job.run_id)
            self.queue.mark_done(job.job_id)
        except Exception as e:
            logger.error("Job failed", job_id=job.job_id, error=str(e))
            self.queue.mark_failed(job.job_id, error=str(e))

if __name__ == "__main__":
    # python -m app.workers.workflow_worker
    worker = build_worker()  # wire dependencies from settings
    worker.start()
```

## WorkflowRunner.enqueue()

```python
def enqueue(self, command: RunWorkflowCommand) -> WorkflowRun:
    run = self.run_repo.create(
        run_id=str(uuid4()),
        correlation_id=str(uuid4()),
        workflow_type=command.workflow_type,
        status=WorkflowStatus.QUEUED,
        input=command.input,
    )
    self.audit.emit(WorkflowEventType.RUN_REQUESTED, run_id=run.run_id, ...)
    self.queue.enqueue(run.run_id, command)
    return run
```

## API Update

```python
# POST /workflow-runs → 202 Accepted
@router.post("/workflow-runs", status_code=202, response_model=WorkflowRunQueuedResponse)
async def create_workflow_run(request: CreateWorkflowRunRequest):
    command = RunWorkflowCommand(...)
    run = runner.enqueue(command)
    return WorkflowRunQueuedResponse(
        run_id=run.run_id,
        status="queued",
        correlation_id=run.correlation_id,
        links={"self": f"/workflow-runs/{run.run_id}", "events": f"/workflow-runs/{run.run_id}/events"}
    )
```

## Acceptance Criteria

- [ ] `POST /workflow-runs` returns `202 {status: "queued"}` immediately (< 100ms)
- [ ] Worker picks up the job within `poll_interval` seconds
- [ ] `GET /workflow-runs/{run_id}` shows status progression: queued → running → completed
- [ ] Worker retries on failure (up to max_attempts), then marks as failed
- [ ] Duplicate jobs (same run_id) are detected and skipped
- [ ] Worker can be started independently: `python -m app.workers.workflow_worker`
- [ ] `run_sync()` still works for CLI and tests
- [ ] All tests pass

## Tests Expected

### Integration — queue

```python
def test_enqueue_creates_job(): ...
def test_dequeue_returns_oldest_pending(): ...
def test_dequeue_returns_none_when_empty(): ...
def test_mark_done_updates_status(): ...
def test_mark_failed_increments_attempts(): ...
def test_mark_failed_sets_final_failed_when_max_attempts_reached(): ...
def test_mark_failed_sets_visibility_for_retry(): ...
```

### Integration — worker

```python
def test_worker_processes_pending_job(): ...
def test_worker_marks_run_as_completed(): ...
def test_worker_handles_job_failure_gracefully(): ...
def test_worker_retries_failed_job(): ...
def test_worker_stops_after_max_attempts(): ...
```

## Documentation to Update

- `docs/implementation-plan.md`: mark Phase 3 as complete.
- `README.md`: add section on running the worker.
