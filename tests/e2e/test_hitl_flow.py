import pytest
import asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import CustomerModel, WorkflowEventModel, WorkflowRunModel
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.main import app
from app.domain.shared.errors import WorkflowError

@pytest.fixture(autouse=True)
def setup_gateway():
    app.dependency_overrides[get_llm_gateway] = lambda: FakeLLMGateway()
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_high_risk_customer_pauses_workflow(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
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

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway()
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "waiting_for_human_review"
    assert data["result"]["decision"] == "human_review"

@pytest.mark.asyncio
async def test_resume_with_approval_completes_workflow(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    # Same setup as before
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK_2",
        name="Charlie Brown (High Risk)",
        monthly_income=10000,
        current_debt=9500,
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_HIGH_RISK_2"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway()
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    # Confirm it paused
    response = await test_client.get(f"/workflow-runs/{run_id}")
    assert response.json()["status"] == "waiting_for_human_review"

    # Now resume it
    resume_payload = {"approved": True, "reviewer_id": "analyst_1", "notes": "OK"}
    resume_response = await test_client.post(f"/workflow-runs/{run_id}/resume", json=resume_payload)
    print("RESUME RESPONSE:", resume_response.status_code, resume_response.text)
    assert resume_response.status_code == 200
    assert resume_response.json()["status"] == "completed"

    # Verify final result
    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["decision"] == "approved"

@pytest.mark.asyncio
async def test_resume_with_rejection_routes_to_rejection(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK_3",
        name="Charlie Brown (High Risk)",
        monthly_income=10000,
        current_debt=9500,
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_HIGH_RISK_3"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway()
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    # Confirm it paused
    response = await test_client.get(f"/workflow-runs/{run_id}")
    assert response.json()["status"] == "waiting_for_human_review"

    # Now resume it with rejection
    resume_payload = {"approved": False, "reviewer_id": "analyst_1", "notes": "Denied"}
    resume_response = await test_client.post(f"/workflow-runs/{run_id}/resume", json=resume_payload)
    assert resume_response.status_code == 200
    assert resume_response.json()["status"] == "completed"

    # Verify final result
    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["decision"] == "rejected"

@pytest.mark.asyncio
async def test_resume_non_paused_run_raises_error(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    # Low risk customer
    c_happy = CustomerModel(
        customer_id="C_HAPPY",
        name="Alice Johnson (Low Risk)",
        monthly_income=10000,
        current_debt=2000,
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
    run_id = response.json()["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway()
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    assert response.json()["status"] == "completed"

    resume_payload = {"approved": True, "reviewer_id": "analyst_1", "notes": "OK"}
    resume_response = await test_client.post(f"/workflow-runs/{run_id}/resume", json=resume_payload)
    assert resume_response.status_code == 409

@pytest.mark.asyncio
async def test_hitl_events_in_audit_trail(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK_4",
        name="Charlie Brown (High Risk)",
        monthly_income=10000,
        current_debt=9500,
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    payload = {
        "workflow_type": "tools_and_lambdas",
        "input": {"customer_id": "C_HIGH_RISK_4"},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=FakeLLMGateway()
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    events_response = await test_client.get(f"/workflow-runs/{run_id}/events")
    assert events_response.status_code == 200
    events = events_response.json()["events"]

    # Expect hitl events (when we paused)
    event_types = [e["event_type"] for e in events]
    assert "workflow.human_review_required" in event_types
