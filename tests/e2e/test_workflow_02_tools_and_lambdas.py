import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import CustomerModel, WorkflowEventModel
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.main import app


@pytest.fixture(autouse=True)
def setup_gateway():
    # Make sure we override the LLM gateway to avoid requiring real OpenAI credentials
    app.dependency_overrides[get_llm_gateway] = lambda: FakeLLMGateway()
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_workflow_02_happy_path_approved(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    # Seed C_HAPPY customer in the transaction-isolated test DB
    c_happy = CustomerModel(
        customer_id="C_HAPPY",
        name="Alice Johnson (Low Risk)",
        monthly_income=10000,
        current_debt=2000,  # debt_ratio = 0.2
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(c_happy)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_HAPPY"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway(),
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["decision"] == "approved"
    assert len(data["errors"]) == 0


@pytest.mark.asyncio
async def test_workflow_02_high_risk_pauses_for_human_review(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    # Seed C_HIGH_RISK customer (high risk > 80)
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK",
        name="Charlie Brown (High Risk)",
        monthly_income=10000,
        current_debt=9500,  # debt_ratio = 0.95
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_HIGH_RISK"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway(),
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "waiting_for_human_review"
    assert data["result"]["decision"] == "human_review"
    assert len(data["errors"]) == 0


@pytest.mark.asyncio
async def test_workflow_02_unknown_customer_fails(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "UNKNOWN_ID"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway(),
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "failed"
    assert data["result"]["decision"] == "error_missing_info"

    # Check that CUSTOMER_NOT_FOUND is inside errors
    errors = data["errors"]
    assert len(errors) > 0
    assert any(err["code"] == "CUSTOMER_NOT_FOUND" for err in errors)


@pytest.mark.asyncio
async def test_workflow_02_lambda_timeout_handled(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    # Seed a customer that simulates timeout
    timeout_customer = CustomerModel(
        customer_id="C_TIMEOUT",
        name="TIMEOUT_SIM",
        monthly_income=5000,
        current_debt=1000,
        credit_history_months=12,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(timeout_customer)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_TIMEOUT"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway(),
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    # It routes to error due to the persistent timeout (all retries fail)
    assert data["status"] == "failed"
    assert any(err["code"] == "RISK_SERVICE_TIMEOUT" for err in data["errors"])


@pytest.mark.asyncio
async def test_workflow_02_audit_trail_complete(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    c_audit = CustomerModel(
        customer_id="C_AUDIT",
        name="Alice Johnson (Low Risk)",
        monthly_income=10000,
        current_debt=2000,
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(c_audit)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_AUDIT"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    import asyncio

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway(),
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    # Verify audit events in DB
    result = await db_session.execute(
        select(WorkflowEventModel)
        .where(WorkflowEventModel.run_id == run_id)
        .order_by(WorkflowEventModel.timestamp)
    )
    events = result.scalars().all()
    assert len(events) > 0
    event_types = [e.event_type for e in events]
    assert "workflow.run.requested" in event_types
    assert "workflow.run.started" in event_types
    assert "workflow.run.completed" in event_types
