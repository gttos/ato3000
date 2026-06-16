import uuid
from typing import Any

from app.api.schemas import WorkflowRunResponse
from app.application.commands import RunWorkflowCommand
from app.application.workflow_registry import WorkflowRegistry
from app.infrastructure.queue import WorkflowJobQueue
from app.infrastructure.repositories import DatabaseAuditLogger, WorkflowRunRepository


class WorkflowRunner:
    def __init__(
        self,
        registry: WorkflowRegistry,
        repository: WorkflowRunRepository,
        audit_logger: DatabaseAuditLogger,
        queue: WorkflowJobQueue | None = None,
    ):
        self.registry = registry
        self.repository = repository
        self.audit_logger = audit_logger
        self.queue = queue

    async def enqueue(self, command: RunWorkflowCommand) -> Any:
        if not self.queue:
            raise ValueError("WorkflowJobQueue is not configured")

        run_id = str(uuid.uuid4())
        correlation_id = command.correlation_id or run_id

        # 1. Create WorkflowRun record with status="queued"
        run = await self.repository.create(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=command.workflow_type,
            status="queued",
            input_data=command.input_data,
        )

        # 2. Emit audit: workflow.run.requested
        await self.audit_logger.log_event(
            run_id=run.run_id,
            correlation_id=run.correlation_id,
            workflow_type=run.workflow_type,
            event_type="workflow.run.requested",
        )

        # 3. Enqueue the job
        await self.queue.enqueue(run.run_id, command)

        return run

    async def run_sync(
        self, command: RunWorkflowCommand, run_id: str | None = None
    ) -> WorkflowRunResponse:
        run_id = run_id or str(uuid.uuid4())
        correlation_id = command.correlation_id or run_id

        # If run doesn't exist (sync path), create it. If it exists (async path), update it.
        model = await self.repository.get(run_id)
        if not model:
            await self.repository.create(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=command.workflow_type,
                status="running",
                input_data=command.input_data,
            )
        else:
            await self.repository.update(run_id=run_id, status="running")

        # 2. Emit audit: workflow.run.started
        await self.audit_logger.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=command.workflow_type,
            event_type="workflow.run.started",
        )

        # 3. Get graph from registry
        graph = self.registry.get_graph(command.workflow_type)
        if graph.checkpointer and hasattr(graph.checkpointer, "setup"):
            if not getattr(graph.checkpointer, "_is_setup", False):
                if hasattr(graph.checkpointer, "conn") and hasattr(
                    graph.checkpointer.conn, "open"
                ):
                    await graph.checkpointer.conn.open()
                await graph.checkpointer.setup()
                graph.checkpointer._is_setup = True

        # 4. Build initial state from command
        initial_state = {
            "run_id": run_id,
            "correlation_id": correlation_id,
            "workflow_type": command.workflow_type,
            "input": command.input_data,
            **command.input_data,
        }

        # 5. Invoke graph
        try:
            # LangGraph config could include thread_id for checkpointer later, but not strictly needed for phase 1 sync
            config = {"configurable": {"thread_id": run_id}}
            final_state = await graph.ainvoke(initial_state, config)

            if graph.checkpointer:
                state_snapshot = await graph.aget_state(config)
                if state_snapshot.next:  # graph has pending nodes = it was interrupted
                    updated_model = await self.repository.update(
                        run_id=run_id,
                        status="waiting_for_human_review",
                        result=final_state,
                    )
                    await self.audit_logger.log_event(
                        run_id=run_id,
                        correlation_id=correlation_id,
                        workflow_type=command.workflow_type,
                        event_type="workflow.human_review_required",
                        metadata={"pending_nodes": list(state_snapshot.next)},
                    )

                    return WorkflowRunResponse(
                        run_id=updated_model.run_id,
                        workflow_type=updated_model.workflow_type,
                        status=updated_model.status,
                        correlation_id=updated_model.correlation_id,
                        created_at=updated_model.created_at,
                        result=final_state,
                        errors=final_state.get("errors", []),
                    )

            # Normal completion
            # Check for errors array in state
            errors = final_state.get("errors", [])
            status = final_state.get("status") or ("failed" if errors else "completed")

            # 6. Update WorkflowRun
            updated_model = await self.repository.update(
                run_id=run_id,
                status=status,
                result=final_state,
                errors=errors,
            )

            # 7. Emit audit
            await self.audit_logger.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=command.workflow_type,
                event_type=f"workflow.run.{status}",
            )

            return WorkflowRunResponse(
                run_id=updated_model.run_id,
                workflow_type=updated_model.workflow_type,
                status=updated_model.status,
                correlation_id=updated_model.correlation_id,
                created_at=updated_model.created_at,
                result=updated_model.result,
                errors=updated_model.errors,
            )

        except Exception as e:
            # Handle unhandled graph exceptions
            import structlog
            from app.infrastructure.log_sanitizer import safe_error_metadata
            
            logger = structlog.get_logger("workflow_runner")
            logger.exception("workflow_execution_failed", run_id=run_id, workflow_type=command.workflow_type)

            updated_model = await self.repository.update(
                run_id=run_id,
                status="failed",
                errors=[safe_error_metadata(e)],
            )
            await self.audit_logger.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=command.workflow_type,
                event_type="workflow.run.failed",
                metadata=safe_error_metadata(e),
            )
            return WorkflowRunResponse(
                run_id=updated_model.run_id,
                workflow_type=updated_model.workflow_type,
                status=updated_model.status,
                correlation_id=updated_model.correlation_id,
                created_at=updated_model.created_at,
                result=updated_model.result,
                errors=updated_model.errors,
            )

    async def resume(self, run_id: str, payload: dict) -> WorkflowRunResponse:
        # Fetch the run
        model = await self.repository.get(run_id)
        if not model:
            raise ValueError(f"Run {run_id} not found")

        if model.status != "waiting_for_human_review":
            raise ValueError(f"Run {run_id} is not waiting for human review")

        config = {"configurable": {"thread_id": run_id}}
        graph = self.registry.get_graph(model.workflow_type)
        if graph.checkpointer and hasattr(graph.checkpointer, "setup"):
            if not getattr(graph.checkpointer, "_is_setup", False):
                if hasattr(graph.checkpointer, "conn") and hasattr(
                    graph.checkpointer.conn, "open"
                ):
                    await graph.checkpointer.conn.open()
                await graph.checkpointer.setup()
                graph.checkpointer._is_setup = True

        # Inject human decision into the checkpoint state
        await graph.aupdate_state(
            config,
            {
                "human_decision": payload,
            },
        )

        await self.repository.update(run_id=run_id, status="running")
        await self.audit_logger.log_event(
            run_id=run_id,
            correlation_id=model.correlation_id,
            workflow_type=model.workflow_type,
            event_type="workflow.run.started",
            metadata={"resumed": True},
        )

        try:
            # Re-invoke from checkpoint
            final_state = await graph.ainvoke(None, config)

            errors = final_state.get("errors", [])
            status = final_state.get("status") or ("failed" if errors else "completed")

            updated_model = await self.repository.update(
                run_id=run_id,
                status=status,
                result=final_state,
                errors=errors,
            )

            await self.audit_logger.log_event(
                run_id=run_id,
                correlation_id=model.correlation_id,
                workflow_type=model.workflow_type,
                event_type=f"workflow.run.{status}",
            )

            return WorkflowRunResponse(
                run_id=updated_model.run_id,
                workflow_type=updated_model.workflow_type,
                status=updated_model.status,
                correlation_id=updated_model.correlation_id,
                created_at=updated_model.created_at,
                result=updated_model.result,
                errors=updated_model.errors,
            )
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import safe_error_metadata
            
            logger = structlog.get_logger("workflow_runner")
            logger.exception("workflow_resume_failed", run_id=run_id)

            updated_model = await self.repository.update(
                run_id=run_id,
                status="failed",
                errors=[safe_error_metadata(e)],
            )
            await self.audit_logger.log_event(
                run_id=run_id,
                correlation_id=model.correlation_id,
                workflow_type=model.workflow_type,
                event_type="workflow.run.failed",
                metadata=safe_error_metadata(e),
            )
            return WorkflowRunResponse(
                run_id=updated_model.run_id,
                workflow_type=updated_model.workflow_type,
                status=updated_model.status,
                correlation_id=updated_model.correlation_id,
                created_at=updated_model.created_at,
                result=updated_model.result,
                errors=updated_model.errors,
            )
