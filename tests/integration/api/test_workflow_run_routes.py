import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_post_workflow_run_returns_202(test_client: AsyncClient):
    payload = {
        "workflow_type": "basic_stateful",
        "input": {"message": "I want to review my credit. Customer ID: 12345"},
    }

    # Needs FakeLLMGateway configuration in dependency override (done in test_client setup)
    response = await test_client.post("/workflow-runs", json=payload)
    print("DEBUG RESPONSE STATUS:", response.status_code)
    print("DEBUG RESPONSE BODY:", response.text)
    assert response.status_code == 202
    data = response.json()
    assert "run_id" in data
    assert data["status"] == "queued"
    assert "links" in data


@pytest.mark.asyncio
async def test_get_workflow_run_returns_run(test_client: AsyncClient):
    # First create one
    payload = {
        "workflow_type": "basic_stateful",
        "input": {"message": "I want to review my credit. Customer ID: 12345"},
    }
    create_response = await test_client.post("/workflow-runs", json=payload)
    assert create_response.status_code == 202
    run_id = create_response.json()["run_id"]

    # Then get it
    get_response = await test_client.get(f"/workflow-runs/{run_id}")
    assert get_response.status_code == 200
    data = get_response.json()
    assert data["run_id"] == run_id
    assert data["status"] == "queued"


@pytest.mark.asyncio
async def test_post_workflow_run_invalid_schema_returns_422(test_client: AsyncClient):
    payload = {
        "workflow_type": "basic_stateful",
        # Missing 'input'
    }
    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_nonexistent_run_returns_404(test_client: AsyncClient):
    response = await test_client.get("/workflow-runs/nonexistent-id")
    assert response.status_code == 404
