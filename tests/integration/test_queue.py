import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowJobModel
from app.application.commands import RunWorkflowCommand
from app.infrastructure.config import settings
from app.infrastructure.queue import WorkflowJobQueue


@pytest.mark.asyncio
async def test_enqueue_creates_job(db_session: AsyncSession):
    queue = WorkflowJobQueue(db_session)
    run_id = str(uuid.uuid4())
    command = RunWorkflowCommand(workflow_type="test", input_data={})

    job_id = await queue.enqueue(run_id, command)

    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one_or_none()

    assert job is not None
    assert job.job_id == job_id
    assert job.run_id == run_id
    assert job.status == "pending"
    assert job.attempts == 0
    assert job.max_attempts == settings.worker_max_attempts


@pytest.mark.asyncio
async def test_dequeue_returns_oldest_pending(db_session: AsyncSession):
    queue = WorkflowJobQueue(db_session)

    # Enqueue two jobs
    run_id1 = str(uuid.uuid4())
    run_id2 = str(uuid.uuid4())
    cmd = RunWorkflowCommand(workflow_type="test", input_data={})

    job_id1 = await queue.enqueue(run_id1, cmd)
    job_id2 = await queue.enqueue(run_id2, cmd)

    # First dequeue should get the first enqueued job
    claimed_job = await queue.dequeue()
    assert claimed_job is not None
    assert claimed_job.job_id == job_id1
    assert claimed_job.status == "processing"
    assert claimed_job.started_at is not None

    # Second dequeue gets the second
    claimed_job2 = await queue.dequeue()
    assert claimed_job2 is not None
    assert claimed_job2.job_id == job_id2


@pytest.mark.asyncio
async def test_dequeue_returns_none_when_empty(db_session: AsyncSession):
    queue = WorkflowJobQueue(db_session)
    claimed_job = await queue.dequeue()
    assert claimed_job is None


@pytest.mark.asyncio
async def test_mark_done_updates_status(db_session: AsyncSession):
    queue = WorkflowJobQueue(db_session)
    job_id = await queue.enqueue(
        str(uuid.uuid4()), RunWorkflowCommand(workflow_type="test", input_data={})
    )

    await queue.mark_done(job_id)

    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one()

    assert job.status == "done"
    assert job.completed_at is not None


@pytest.mark.asyncio
async def test_mark_failed_increments_attempts(db_session: AsyncSession):
    queue = WorkflowJobQueue(db_session)
    job_id = await queue.enqueue(
        str(uuid.uuid4()), RunWorkflowCommand(workflow_type="test", input_data={})
    )

    await queue.mark_failed(job_id, error="test error")

    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one()

    assert job.status == "pending"
    assert job.attempts == 1
    assert job.error == "test error"
    assert job.visible_after > datetime.now(UTC)


@pytest.mark.asyncio
async def test_mark_failed_sets_final_failed_when_max_attempts_reached(
    db_session: AsyncSession,
):
    queue = WorkflowJobQueue(db_session)
    job_id = await queue.enqueue(
        str(uuid.uuid4()), RunWorkflowCommand(workflow_type="test", input_data={})
    )

    # Fail max_attempts times
    max_attempts = settings.worker_max_attempts
    for _ in range(max_attempts):
        await queue.mark_failed(job_id, error="test error")

    stmt = select(WorkflowJobModel).where(WorkflowJobModel.job_id == job_id)
    result = await db_session.execute(stmt)
    job = result.scalar_one()

    assert job.status == "failed"
    assert job.attempts == max_attempts
    assert job.completed_at is not None
