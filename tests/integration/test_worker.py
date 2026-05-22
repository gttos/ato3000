import asyncio
import json
import uuid
from unittest.mock import patch

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowJobModel
from app.application.commands import RunWorkflowCommand
from app.infrastructure.queue import WorkflowJobQueue
from app.workers.workflow_worker import WorkflowWorker


# Helper mock for runner to test worker logic
class MockRunner:
    def __init__(self, should_fail=False):
        self.should_fail = should_fail
        self.called_commands = []
        self.run_ids = []

    async def run_sync(self, command, run_id):
        self.called_commands.append(command)
        self.run_ids.append(run_id)
        if self.should_fail:
            raise Exception("Mock runner failed")


@pytest.mark.asyncio
async def test_worker_processes_pending_job(
    db_session: AsyncSession, testing_session_local
):
    queue = WorkflowJobQueue(db_session)
    run_id = str(uuid.uuid4())
    cmd = RunWorkflowCommand(
        workflow_type="basic_stateful", input_data={"test": "data"}
    )

    # Clear table to avoid pollution
    await db_session.execute(delete(WorkflowJobModel))
    await db_session.commit()

    # 1. Enqueue job
    job_id = await queue.enqueue(run_id, cmd)
    await db_session.commit()  # Important since worker creates a new session internally but here we are patching it

    worker = WorkflowWorker(poll_interval=0.1, session_maker=testing_session_local)

    # Mock the internal logic to avoid complex DB setup in registry
    mock_runner = MockRunner()

    async def mock_process_job(job, session, queue_arg):
        await mock_runner.run_sync(
            RunWorkflowCommand(**json.loads(job.payload)), job.run_id
        )
        await queue_arg.mark_done(job.job_id)
        await session.commit()

    # Need a separate function to run worker loop slightly to consume job
    async def run_worker():
        task = asyncio.create_task(worker.start())
        await asyncio.sleep(0.2)
        worker.stop()
        await task

    with patch.object(worker, "_process_job", side_effect=mock_process_job):
        await run_worker()

    assert len(mock_runner.called_commands) == 1
    assert mock_runner.called_commands[0].workflow_type == "basic_stateful"
    assert mock_runner.run_ids[0] == run_id

    # Check job status
    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one()
    assert job.status == "done"


@pytest.mark.asyncio
async def test_worker_handles_job_failure_gracefully(
    db_session: AsyncSession, testing_session_local
):
    queue = WorkflowJobQueue(db_session)
    run_id = str(uuid.uuid4())
    cmd = RunWorkflowCommand(workflow_type="basic_stateful", input_data={})

    # Clear table to avoid pollution
    await db_session.execute(delete(WorkflowJobModel))
    await db_session.commit()

    job_id = await queue.enqueue(run_id, cmd)
    await db_session.commit()

    worker = WorkflowWorker(poll_interval=0.1, session_maker=testing_session_local)
    mock_runner = MockRunner(should_fail=True)

    async def mock_process_job(job, session, queue_arg):
        try:
            await mock_runner.run_sync(
                RunWorkflowCommand(**json.loads(job.payload)), job.run_id
            )
        except Exception as e:
            await queue_arg.mark_failed(job.job_id, error=str(e))
            await session.commit()

    async def run_worker():
        task = asyncio.create_task(worker.start())
        await asyncio.sleep(0.2)
        worker.stop()
        await task

    with patch.object(worker, "_process_job", side_effect=mock_process_job):
        await run_worker()

    assert len(mock_runner.called_commands) == 1

    # Check job status (should be pending with 1 attempt)
    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one()
    assert job.status == "pending"
    assert job.attempts == 1
    assert "Mock runner failed" in job.error
