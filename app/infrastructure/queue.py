import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowJobModel
from app.application.commands import RunWorkflowCommand
from app.infrastructure.config import settings


class WorkflowJobQueue:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def enqueue(self, run_id: str, command: RunWorkflowCommand) -> str:
        """Insert a new job. Returns job_id."""
        job_id = str(uuid.uuid4())
        job = WorkflowJobModel(
            job_id=job_id,
            run_id=run_id,
            workflow_type=command.workflow_type,
            status="pending",
            payload=command.model_dump_json(),
            max_attempts=settings.worker_max_attempts,
        )
        self.session.add(job)
        await self.session.flush()
        return job_id

    async def dequeue(self) -> WorkflowJobModel | None:
        """Claim the next pending job (atomic: select + update to processing).
        Returns None if queue is empty.
        Must use SELECT FOR UPDATE SKIP LOCKED to support concurrent worker processes."""
        now = datetime.now(UTC)

        # Select one pending job that is visible
        stmt = (
            select(WorkflowJobModel.job_id)
            .where(
                WorkflowJobModel.status == "pending",
                WorkflowJobModel.visible_after <= now,
            )
            .order_by(WorkflowJobModel.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        result = await self.session.execute(stmt)
        job_id = result.scalar_one_or_none()

        if not job_id:
            return None

        # Update the claimed job to processing
        update_stmt = (
            update(WorkflowJobModel)
            .where(WorkflowJobModel.job_id == job_id)
            .values(
                status="processing",
                started_at=now,
            )
            .returning(WorkflowJobModel)
        )
        update_result = await self.session.execute(update_stmt)
        job = update_result.scalar_one()
        await self.session.flush()
        return job

    async def mark_done(self, job_id: str) -> None:
        stmt = (
            update(WorkflowJobModel)
            .where(WorkflowJobModel.job_id == job_id)
            .values(
                status="done",
                completed_at=datetime.now(UTC),
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def mark_failed(
        self, job_id: str, error: str, retry_after_seconds: int = 30
    ) -> None:
        """Increment attempts. If attempts >= max_attempts: status=failed.
        Otherwise: status=pending, visible_after=now+retry_after_seconds."""
        now = datetime.now(UTC)

        # Get current job to check attempts
        job = await self.session.get(WorkflowJobModel, job_id)
        if not job:
            return

        new_attempts = job.attempts + 1
        is_final_failure = new_attempts >= job.max_attempts

        stmt = (
            update(WorkflowJobModel)
            .where(WorkflowJobModel.job_id == job_id)
            .values(
                status="failed" if is_final_failure else "pending",
                attempts=new_attempts,
                error=error,
                completed_at=now if is_final_failure else None,
                visible_after=now + timedelta(seconds=retry_after_seconds)
                if not is_final_failure
                else job.visible_after,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def get_pending_count(self) -> int:
        now = datetime.now(UTC)
        stmt = select(func.count()).where(
            WorkflowJobModel.status == "pending",
            WorkflowJobModel.visible_after <= now,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
