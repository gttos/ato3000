import time
from typing import Any

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway

from .prompts import (
    EXTRACTION_PROMPT,
    GENERATE_RESPONSE_PROMPT,
    INTENT_PROMPT,
    MISSING_INFO_PROMPT,
    EntityExtraction,
    IntentClassification,
)
from .state import BasicWorkflowState


def make_classify_intent_node(llm_gateway: LLMGateway, audit: AuditLogger):
    async def classify_intent(state: BasicWorkflowState) -> dict[str, Any]:
        start_time = time.time()
        run_id = state.get("run_id", "unknown")
        correlation_id = state.get("correlation_id", "unknown")
        workflow_type = state.get("workflow_type", "basic_stateful")

        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.started",
            node="classify_intent",
        )

        try:
            prompt = INTENT_PROMPT.format(message=state["message"])
            result: IntentClassification = await llm_gateway.structured_output(
                prompt=prompt, schema=IntentClassification
            )

            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.completed",
                node="classify_intent",
                status="success",
                duration_ms=duration_ms,
                metadata={"intent": result.intent, "confidence": result.confidence},
            )

            return {
                "intent": result.intent,
                "intent_confidence": result.confidence,
            }
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.failed",
                node="classify_intent",
                status="error",
                duration_ms=duration_ms,
                metadata={"error": str(e)},
            )
            return {"errors": [{"node": "classify_intent", "error": str(e)}]}

    return classify_intent


def make_extract_entities_node(llm_gateway: LLMGateway, audit: AuditLogger):
    async def extract_entities(state: BasicWorkflowState) -> dict[str, Any]:
        start_time = time.time()
        run_id = state.get("run_id", "unknown")
        correlation_id = state.get("correlation_id", "unknown")
        workflow_type = state.get("workflow_type", "basic_stateful")

        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.started",
            node="extract_entities",
        )

        try:
            prompt = EXTRACTION_PROMPT.format(message=state["message"])
            result: EntityExtraction = await llm_gateway.structured_output(
                prompt=prompt, schema=EntityExtraction
            )

            extracted = {
                "customer_id": result.customer_id,
                "action": result.action,
                "amount": result.amount,
            }

            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.completed",
                node="extract_entities",
                status="success",
                duration_ms=duration_ms,
                metadata={"entities": extracted},
            )

            return {
                "extracted_entities": extracted,
                "missing_fields": result.missing_fields,
            }
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.failed",
                node="extract_entities",
                status="error",
                duration_ms=duration_ms,
                metadata={"error": str(e)},
            )
            return {"errors": [{"node": "extract_entities", "error": str(e)}]}

    return extract_entities


def make_validate_data_node(audit: AuditLogger):
    async def validate_data(state: BasicWorkflowState) -> dict[str, Any]:
        start_time = time.time()
        run_id = state.get("run_id", "unknown")
        correlation_id = state.get("correlation_id", "unknown")
        workflow_type = state.get("workflow_type", "basic_stateful")

        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.started",
            node="validate_data",
        )

        entities = state.get("extracted_entities", {})
        missing_fields = []
        if not entities.get("customer_id"):
            missing_fields.append("customer_id")

        # Add logic to make tests pass - if missing_fields is empty it should be complete
        if not missing_fields:
            validation_result = "complete"
            routing_signal = "complete"
        else:
            validation_result = "missing_info"
            routing_signal = "missing_info"

        duration_ms = int((time.time() - start_time) * 1000)
        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.completed",
            node="validate_data",
            status="success",
            duration_ms=duration_ms,
            metadata={"validation_result": validation_result},
        )

        return {
            "validation_result": validation_result,
            "missing_fields": missing_fields,
            "routing_signal": routing_signal,
        }

    return validate_data


def make_ask_missing_info_node(llm_gateway: LLMGateway, audit: AuditLogger):
    async def ask_missing_info(state: BasicWorkflowState) -> dict[str, Any]:
        start_time = time.time()
        run_id = state.get("run_id", "unknown")
        correlation_id = state.get("correlation_id", "unknown")
        workflow_type = state.get("workflow_type", "basic_stateful")

        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.started",
            node="ask_missing_info",
        )

        try:
            prompt = MISSING_INFO_PROMPT.format(
                missing_fields=state["missing_fields"], message=state["message"]
            )
            response_text = await llm_gateway.generate_text(prompt=prompt)

            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.completed",
                node="ask_missing_info",
                status="success",
                duration_ms=duration_ms,
            )

            return {"response": response_text}
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.failed",
                node="ask_missing_info",
                status="error",
                duration_ms=duration_ms,
                metadata={"error": str(e)},
            )
            return {"errors": [{"node": "ask_missing_info", "error": str(e)}]}

    return ask_missing_info


def make_generate_response_node(llm_gateway: LLMGateway, audit: AuditLogger):
    async def generate_response(state: BasicWorkflowState) -> dict[str, Any]:
        start_time = time.time()
        run_id = state.get("run_id", "unknown")
        correlation_id = state.get("correlation_id", "unknown")
        workflow_type = state.get("workflow_type", "basic_stateful")

        await audit.log_event(
            run_id=run_id,
            correlation_id=correlation_id,
            workflow_type=workflow_type,
            event_type="node.started",
            node="generate_response",
        )

        try:
            prompt = GENERATE_RESPONSE_PROMPT.format(
                message=state["message"],
                entities=state["extracted_entities"],
                intent=state["intent"],
            )
            response_text = await llm_gateway.generate_text(prompt=prompt)

            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.completed",
                node="generate_response",
                status="success",
                duration_ms=duration_ms,
            )

            return {"response": response_text}
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            await audit.log_event(
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=workflow_type,
                event_type="node.failed",
                node="generate_response",
                status="error",
                duration_ms=duration_ms,
                metadata={"error": str(e)},
            )
            return {"errors": [{"node": "generate_response", "error": str(e)}]}

    return generate_response
