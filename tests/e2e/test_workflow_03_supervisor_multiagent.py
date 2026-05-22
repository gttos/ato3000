import asyncio
import importlib

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import CustomerModel, WorkflowEventModel
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.main import app

prompts_module = importlib.import_module(
    "app.workflows.03_supervisor_multiagent.prompts"
)
FinancialRequestExtraction = prompts_module.FinancialRequestExtraction
from app.workers.workflow_worker import WorkflowWorker


@pytest.fixture
def clean_gateway():
    gateway = FakeLLMGateway()
    app.dependency_overrides[get_llm_gateway] = lambda: gateway
    yield gateway
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_happy_path_low_risk_approved(
    test_client: AsyncClient,
    db_session: AsyncSession,
    testing_session_local,
    clean_gateway: FakeLLMGateway,
):
    # Seed low-risk customer
    c_happy = CustomerModel(
        customer_id="C_HAPPY",
        name="Alice LowRisk",
        monthly_income=10000,
        current_debt=2000,  # debt ratio 0.2
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(c_happy)
    await db_session.commit()

    # Mock high confidence extraction
    clean_gateway.mock_structured_output(
        FinancialRequestExtraction,
        FinancialRequestExtraction(
            product_type="loan",
            amount=5000.0,
            customer_id="C_HAPPY",
            confidence=0.95,
            reasoning="Perfect customer raw request info.",
        ),
    )

    clean_gateway.mock_text_output(
        "factors", "Low risk factors based on excellent history."
    )
    clean_gateway.mock_text_output(
        "Product Type:", "Final decision: approved. The customer is highly eligible."
    )

    payload = {
        "workflow_type": "supervisor_multiagent",
        "input": {
            "raw_request": "I would like to apply for a $5000 loan. My customer ID is C_HAPPY."
        },
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=clean_gateway,
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.6)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["final_decision"] == "approved"
    assert "completed_agents" in data["result"]
    assert "document_agent" in data["result"]["completed_agents"]
    assert "risk_agent" in data["result"]["completed_agents"]
    assert "compliance_agent" in data["result"]["completed_agents"]
    assert "summary_agent" in data["result"]["completed_agents"]


@pytest.mark.asyncio
async def test_high_risk_triggers_hitl(
    test_client: AsyncClient,
    db_session: AsyncSession,
    testing_session_local,
    clean_gateway: FakeLLMGateway,
):
    # Seed high-risk customer
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK",
        name="Bob HighRisk",
        monthly_income=10000,
        current_debt=9500,  # debt ratio 0.95
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    # Mock high confidence extraction
    clean_gateway.mock_structured_output(
        FinancialRequestExtraction,
        FinancialRequestExtraction(
            product_type="loan",
            amount=5000.0,
            customer_id="C_HIGH_RISK",
            confidence=0.95,
            reasoning="Valid request extracted, high risk customer.",
        ),
    )

    clean_gateway.mock_text_output(
        "factors", "Very high risk factors, debt ratio is over limit."
    )

    payload = {
        "workflow_type": "supervisor_multiagent",
        "input": {
            "raw_request": "I need a loan for $5000. My customer ID is C_HIGH_RISK."
        },
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=clean_gateway,
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.6)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "waiting_for_human_review"
    assert data["result"]["final_decision"] == "referred"


@pytest.mark.asyncio
async def test_ambiguous_document_triggers_hitl(
    test_client: AsyncClient,
    db_session: AsyncSession,
    testing_session_local,
    clean_gateway: FakeLLMGateway,
):
    # Seed customer
    c_happy = CustomerModel(
        customer_id="C_HAPPY",
        name="Alice LowRisk",
        monthly_income=10000,
        current_debt=2000,
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(c_happy)
    await db_session.commit()

    # Mock extraction with low confidence (< 0.7)
    clean_gateway.mock_structured_output(
        FinancialRequestExtraction,
        FinancialRequestExtraction(
            product_type=None,
            amount=None,
            customer_id="C_HAPPY",
            confidence=0.5,  # ambiguous
            reasoning="Very unclear and missing critical info.",
        ),
    )

    payload = {
        "workflow_type": "supervisor_multiagent",
        "input": {"raw_request": "Something vague request..."},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=clean_gateway,
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.6)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "waiting_for_human_review"
    assert data["result"]["final_decision"] == "referred"


@pytest.mark.asyncio
async def test_each_agent_appears_in_audit(
    test_client: AsyncClient,
    db_session: AsyncSession,
    testing_session_local,
    clean_gateway: FakeLLMGateway,
):
    # Seed low-risk customer
    c_happy = CustomerModel(
        customer_id="C_HAPPY",
        name="Alice LowRisk",
        monthly_income=10000,
        current_debt=2000,
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active",
    )
    db_session.add(c_happy)
    await db_session.commit()

    # Mock high confidence extraction
    clean_gateway.mock_structured_output(
        FinancialRequestExtraction,
        FinancialRequestExtraction(
            product_type="loan",
            amount=5000.0,
            customer_id="C_HAPPY",
            confidence=0.95,
            reasoning="Perfect raw request.",
        ),
    )
    clean_gateway.mock_text_output("factors", "Low risk explanation.")
    clean_gateway.mock_text_output("Product Type:", "Approved summary.")

    payload = {
        "workflow_type": "supervisor_multiagent",
        "input": {"raw_request": "I would like a $5000 loan for customer C_HAPPY."},
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=clean_gateway,
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.6)
    worker.stop()
    await task

    # Query events from database
    result = await db_session.execute(
        select(WorkflowEventModel)
        .where(WorkflowEventModel.run_id == run_id)
        .order_by(WorkflowEventModel.timestamp)
    )
    events = result.scalars().all()
    event_nodes = [e.node for e in events if e.node is not None]

    assert "document_agent" in event_nodes
    assert "load_customer" in event_nodes
    assert "risk_agent" in event_nodes
    assert "compliance_agent" in event_nodes
    assert "summary_agent" in event_nodes


@pytest.mark.asyncio
async def test_resume_after_hitl_completes(
    test_client: AsyncClient,
    db_session: AsyncSession,
    testing_session_local,
    clean_gateway: FakeLLMGateway,
):
    # Seed high-risk customer
    c_high_risk = CustomerModel(
        customer_id="C_HIGH_RISK_RESUME",
        name="Bob HighRisk",
        monthly_income=10000,
        current_debt=9500,
        credit_history_months=3,
        missed_payments_last_12m=5,
        status="active",
    )
    db_session.add(c_high_risk)
    await db_session.commit()

    clean_gateway.mock_structured_output(
        FinancialRequestExtraction,
        FinancialRequestExtraction(
            product_type="loan",
            amount=5000.0,
            customer_id="C_HIGH_RISK_RESUME",
            confidence=0.95,
            reasoning="Valid high risk.",
        ),
    )
    clean_gateway.mock_text_output("factors", "High risk explanation.")
    clean_gateway.mock_text_output("Product Type:", "Resumed and approved.")

    payload = {
        "workflow_type": "supervisor_multiagent",
        "input": {
            "raw_request": "I need a loan for $5000. My customer ID is C_HIGH_RISK_RESUME."
        },
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    worker = WorkflowWorker(
        poll_interval=0.1,
        session_maker=testing_session_local,
        llm_gateway=clean_gateway,
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.6)
    worker.stop()
    await task

    # Confirm paused
    response = await test_client.get(f"/workflow-runs/{run_id}")
    assert response.json()["status"] == "waiting_for_human_review"

    # Now resume with approval
    resume_payload = {
        "approved": True,
        "reviewer_id": "manager_1",
        "notes": "Looks OK to me",
    }
    resume_response = await test_client.post(
        f"/workflow-runs/{run_id}/resume", json=resume_payload
    )
    assert resume_response.status_code == 200
    assert resume_response.json()["status"] == "completed"

    # Verify final result
    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["final_decision"] == "approved"
