import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowEventModel, WorkflowRunModel
from app.observability.audit import AuditLogger


class WorkflowRunRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        run_id: str,
        correlation_id: str,
        workflow_type: str,
        status: str,
        input_data: dict[str, Any],
    ) -> WorkflowRunModel:
        model = WorkflowRunModel(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            status=status,
            input=input_data,
            errors=[],
        )
        self.session.add(model)
        await self.session.flush()
        return model

    async def update(
        self,
        run_id: str,
        status: str,
        result: dict[str, Any] | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> WorkflowRunModel | None:
        model = await self.session.get(WorkflowRunModel, run_id)
        if not model:
            return None

        model.status = status
        if result is not None:
            model.result = result
        if errors is not None:
            model.errors = errors

        if status in ("completed", "failed"):
            model.completed_at = datetime.now(UTC)

        await self.session.flush()
        return model

    async def get(self, run_id: str) -> WorkflowRunModel | None:
        return await self.session.get(WorkflowRunModel, run_id)


import asyncio

class DatabaseAuditLogger(AuditLogger):
    def __init__(self, session: AsyncSession):
        self.session = session
        self._lock = asyncio.Lock()

    async def log_event(
        self,
        run_id: str,
        correlation_id: str,
        workflow_type: str,
        event_type: str,
        node: str | None = None,
        status: str | None = None,
        duration_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        event = WorkflowEventModel(
            event_id=str(uuid.uuid4()),
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type=event_type,
            node=node,
            status=status,
            duration_ms=duration_ms,
            metadata_=metadata or {},
        )
        async with self._lock:
            self.session.add(event)
            # Flush to ensure it's written inside the transaction
            await self.session.flush()

    async def list_by_run(self, run_id: str) -> list[WorkflowEventModel]:
        from sqlalchemy import select

        stmt = (
            select(WorkflowEventModel)
            .where(WorkflowEventModel.run_id == run_id)
            .order_by(WorkflowEventModel.timestamp.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
