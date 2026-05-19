import importlib

import pytest

from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.observability.audit import AuditLogger

# We use importlib to import from directories starting with numbers
prompts_module = importlib.import_module("app.workflows.01_basic_stateful.prompts")
IntentClassification = prompts_module.IntentClassification
EntityExtraction = prompts_module.EntityExtraction

nodes_module = importlib.import_module("app.workflows.01_basic_stateful.nodes")
make_classify_intent_node = nodes_module.make_classify_intent_node
make_extract_entities_node = nodes_module.make_extract_entities_node
make_validate_data_node = nodes_module.make_validate_data_node
make_generate_response_node = nodes_module.make_generate_response_node
make_ask_missing_info_node = nodes_module.make_ask_missing_info_node


class FakeAuditLogger(AuditLogger):
    def __init__(self):
        self.events = []

    async def log_event(self, **kwargs):
        self.events.append(kwargs)


@pytest.mark.asyncio
async def test_classify_intent_returns_intent():
    gateway = FakeLLMGateway()
    audit = FakeAuditLogger()

    gateway.mock_structured_output(
        IntentClassification,
        IntentClassification(intent="credit_review", confidence=0.9, reasoning="Test"),
    )

    node = make_classify_intent_node(gateway, audit)
    state = {
        "message": "I want to review my credit",
        "run_id": "1",
        "correlation_id": "1",
        "workflow_type": "basic_stateful",
    }
    result = await node(state)

    assert result["intent"] == "credit_review"
    assert result["intent_confidence"] == 0.9


@pytest.mark.asyncio
async def test_classify_intent_on_llm_failure_populates_errors():
    class BrokenLLMGateway(FakeLLMGateway):
        async def structured_output(self, prompt, schema, **kwargs):
            raise ValueError("LLMInvalidJSONError")

    gateway = BrokenLLMGateway()
    audit = FakeAuditLogger()
    node = make_classify_intent_node(gateway, audit)

    state = {
        "message": "I want to review my credit",
        "run_id": "1",
        "correlation_id": "1",
        "workflow_type": "basic_stateful",
    }
    result = await node(state)

    assert "errors" in result
    assert result["errors"][0]["node"] == "classify_intent"
    assert "LLMInvalidJSONError" in result["errors"][0]["error"]


@pytest.mark.asyncio
async def test_validate_data_complete_when_all_fields_present():
    audit = FakeAuditLogger()
    node = make_validate_data_node(audit)

    state = {
        "message": "test",
        "run_id": "1",
        "correlation_id": "1",
        "workflow_type": "basic_stateful",
        "extracted_entities": {"customer_id": "123", "amount": 50.0},
    }
    result = await node(state)

    assert result["validation_result"] == "complete"
    assert result["routing_signal"] == "complete"
    assert result["missing_fields"] == []


@pytest.mark.asyncio
async def test_validate_data_missing_info_when_customer_id_absent():
    audit = FakeAuditLogger()
    node = make_validate_data_node(audit)

    state = {
        "message": "test",
        "run_id": "1",
        "correlation_id": "1",
        "workflow_type": "basic_stateful",
        "extracted_entities": {"amount": 50.0},
    }
    result = await node(state)

    assert result["validation_result"] == "missing_info"
    assert result["routing_signal"] == "missing_info"
    assert result["missing_fields"] == ["customer_id"]


@pytest.mark.asyncio
async def test_generate_response_returns_string():
    gateway = FakeLLMGateway()
    gateway.mock_text_output("", "Your request is complete.")
    audit = FakeAuditLogger()
    node = make_generate_response_node(gateway, audit)

    state = {
        "message": "increase limit",
        "extracted_entities": {"customer_id": "123"},
        "intent": "credit_review",
        "run_id": "1",
        "correlation_id": "1",
        "workflow_type": "basic_stateful",
    }
    result = await node(state)

    assert result["response"] == "Your request is complete."
