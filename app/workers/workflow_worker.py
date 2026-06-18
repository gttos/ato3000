import asyncio
import json
import logging

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.observability.tracing import set_correlation_id

from app.adapters.db.models import WorkflowJobModel
from app.adapters.llm.langchain_gateway import LangChainLLMGateway
from app.application.commands import RunWorkflowCommand
from app.application.workflow_registry import WorkflowRegistry
from app.application.workflow_runner import WorkflowRunner
from app.infrastructure.config import settings
from app.infrastructure.db import async_session_maker
from app.infrastructure.queue import WorkflowJobQueue
from app.infrastructure.repositories import DatabaseAuditLogger, WorkflowRunRepository

logger = structlog.get_logger("worker")


class WorkflowWorker:
    def __init__(
        self,
        poll_interval: float = float(settings.worker_poll_interval_seconds),
        session_maker=None,
        llm_gateway=None,
    ):
        self.poll_interval = poll_interval
        self.session_maker = session_maker or async_session_maker
        self.llm_gateway = llm_gateway
        self._running = False

    async def start(self) -> None:
        """Start the polling loop (blocking)."""
        self._running = True
        logger.info("workflow_worker_started", poll_interval=self.poll_interval)
        while self._running:
            try:
                # We need a new session for each poll iteration
                async with self.session_maker() as session:
                    queue = WorkflowJobQueue(session)
                    job = await queue.dequeue()
                    if job:
                        await self._process_job(job, session, queue)
                    else:
                        await asyncio.sleep(self.poll_interval)
            except Exception:
                logger.exception("Worker loop error occurred")
                await asyncio.sleep(self.poll_interval)

    def stop(self) -> None:
        self._running = False

    async def _process_job(
        self, job: WorkflowJobModel, session: AsyncSession, queue: WorkflowJobQueue
    ) -> None:
        """Execute one job. Handle errors and retry logic."""
        job_id = job.job_id
        run_id = job.run_id
        try:
            command = RunWorkflowCommand(**json.loads(job.payload))

            # Set context variable for logs in this task
            set_correlation_id(command.correlation_id or run_id)

            logger.info("processing_job", job_id=job_id, run_id=run_id)

            # Resolve dependencies to execute runner.run_sync
            repository = WorkflowRunRepository(session)
            audit_logger = DatabaseAuditLogger(session)
            llm_gateway = self.llm_gateway or LangChainLLMGateway()
            registry = WorkflowRegistry(
                llm_gateway=llm_gateway, audit_logger=audit_logger, session=session
            )
            runner = WorkflowRunner(
                registry=registry,
                repository=repository,
                audit_logger=audit_logger,
                queue=queue,
            )

            # Execution
            await runner.run_sync(command, run_id=run_id)

            # Mark done
            await queue.mark_done(job_id)
            await session.commit()
            logger.info("job_successfully_processed", job_id=job_id)
        except Exception as e:
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger.exception("job_failed", job_id=job_id)
            try:
                await queue.mark_failed(job_id, error=sanitize_error_message(e))
                await session.commit()
            except Exception:
                logger.exception("failed_to_mark_job_as_failed", job_id=job_id)


if __name__ == "__main__":
    worker = WorkflowWorker()
    asyncio.run(worker.start())
