import importlib

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowEventModel
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.main import app

prompts_module = importlib.import_module("app.workflows.01_basic_stateful.prompts")
IntentClassification = prompts_module.IntentClassification
EntityExtraction = prompts_module.EntityExtraction


def setup_fake_gateway_complete() -> FakeLLMGateway:
    gateway = FakeLLMGateway()
    gateway.mock_structured_output(
        IntentClassification,
        IntentClassification(intent="credit_review", confidence=0.9, reasoning="Test"),
    )
    gateway.mock_structured_output(
        EntityExtraction,
        EntityExtraction(
            customer_id="12345", action="increase", amount=500.0, missing_fields=[]
        ),
    )
    gateway.mock_text_output("", "Your request is completed.")
    return gateway


def setup_fake_gateway_missing_info() -> FakeLLMGateway:
    gateway = FakeLLMGateway()
    gateway.mock_structured_output(
        IntentClassification,
        IntentClassification(intent="credit_review", confidence=0.9, reasoning="Test"),
    )
    gateway.mock_structured_output(
        EntityExtraction,
        EntityExtraction(
            customer_id=None,
            action="increase",
            amount=500.0,
            missing_fields=["customer_id"],
        ),
    )
    gateway.mock_text_output("", "Please provide your customer ID.")
    return gateway


@pytest.mark.asyncio
async def test_happy_path_with_complete_message(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    fake_gateway = setup_fake_gateway_complete()
    app.dependency_overrides[get_llm_gateway] = lambda: fake_gateway

    payload = {
        "workflow_type": "basic_stateful",
        "input": {"message": "Increase limit by 500 for customer 12345"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    data = response.json()
    run_id = data["run_id"]
    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1, session_maker=testing_session_local, llm_gateway=fake_gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["response"] == "Your request is completed."


@pytest.mark.asyncio
async def test_missing_info_path(test_client: AsyncClient, testing_session_local):
    fake_gateway = setup_fake_gateway_missing_info()
    app.dependency_overrides[get_llm_gateway] = lambda: fake_gateway

    payload = {
        "workflow_type": "basic_stateful",
        "input": {"message": "Increase limit by 500"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    data = response.json()
    run_id = data["run_id"]
    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1, session_maker=testing_session_local, llm_gateway=fake_gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["response"] == "Please provide your customer ID."


@pytest.mark.asyncio
async def test_audit_events_are_recorded(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    fake_gateway = setup_fake_gateway_complete()
    app.dependency_overrides[get_llm_gateway] = lambda: fake_gateway

    payload = {
        "workflow_type": "basic_stateful",
        "input": {"message": "Increase limit by 500 for customer 12345"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]
    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1, session_maker=testing_session_local, llm_gateway=fake_gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    # Query events from DB
    result = await db_session.execute(
        select(WorkflowEventModel).where(WorkflowEventModel.run_id == run_id)
    )
    events = result.scalars().all()

    assert (
        len(events) >= 8
    )  # run_started, node_started/completed (x3 for happy path), run_completed
    event_types = [e.event_type for e in events]
    assert "workflow.run.started" in event_types
    assert "node.started" in event_types
    assert "node.completed" in event_types
    assert "workflow.run.completed" in event_types
