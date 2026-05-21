import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.llm.langchain_gateway import LangChainLLMGateway
from app.api.schemas import CreateWorkflowRunRequest, WorkflowRunResponse
from app.application.commands import RunWorkflowCommand
from app.application.workflow_registry import WorkflowRegistry
from app.application.workflow_runner import WorkflowRunner
from app.infrastructure.db import get_db_session
from app.infrastructure.repositories import DatabaseAuditLogger, WorkflowRunRepository
from app.ports.llm import LLMGateway

router = APIRouter(prefix="/workflow-runs", tags=["Workflow Runs"])


def get_llm_gateway() -> LLMGateway:
    # Factory for LLM Gateway - can be overridden in tests
    return LangChainLLMGateway()


@router.post("", response_model=WorkflowRunResponse, status_code=201)
async def create_workflow_run(
    request: CreateWorkflowRunRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    llm_gateway: Annotated[LLMGateway, Depends(get_llm_gateway)],
) -> WorkflowRunResponse:
    try:
        # Resolve dependencies
        repository = WorkflowRunRepository(session)
        audit_logger = DatabaseAuditLogger(session)
        registry = WorkflowRegistry(
            llm_gateway=llm_gateway, audit_logger=audit_logger, session=session
        )
        runner = WorkflowRunner(
            registry=registry, repository=repository, audit_logger=audit_logger
        )

        command = RunWorkflowCommand(
            workflow_type=request.workflow_type,
            input_data=request.input,
            metadata=request.metadata,
            correlation_id=request.metadata.get("correlation_id", str(uuid.uuid4())),
        )

        # We run the entire flow within one transaction for the sync phase
        async with session.begin():
            response = await runner.run_sync(command)

        return response
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Internal Server Error: {str(e)}"
        ) from e


@router.get("/{run_id}", response_model=WorkflowRunResponse)
async def get_workflow_run(
    run_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRunResponse:
    repository = WorkflowRunRepository(session)

    async with session.begin():
        model = await repository.get(run_id)
        if not model:
            raise HTTPException(status_code=404, detail="Workflow run not found")

        return WorkflowRunResponse(
            run_id=model.run_id,
            workflow_type=model.workflow_type,
            status=model.status,
            correlation_id=model.correlation_id,
            created_at=model.created_at,
            result=model.result,
            errors=model.errors,
        )
