import functools
import time
from typing import Any, Protocol

from app.domain.shared.errors import WorkflowEventType


class AuditLogger(Protocol):
    """Protocol for logging auditable workflow events."""

    async def log_event(
        self,
        run_id: str,
        correlation_id: str,
        workflow_type: str,
        event_type: str,
        node: str | None = None,
        status: str | None = None,
        duration_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log a workflow event to a persistent store."""
        ...


def audit_node(node_name: str, audit_logger: AuditLogger):
    """Decorator factory that wraps a LangGraph node function with audit events."""

    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(state: dict, *args, **kwargs):
            run_id = state.get("run_id", "unknown")
            correlation_id = state.get("correlation_id", "unknown")

            await audit_logger.log_event(
                event_type=WorkflowEventType.NODE_STARTED,
                run_id=run_id,
                correlation_id=correlation_id,
                workflow_type=state.get("workflow_type", "unknown"),
                node=node_name,
            )

            start_ns = time.perf_counter_ns()
            try:
                result = await fn(state, *args, **kwargs)
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000

                metadata = {}
                if isinstance(result, dict):
                    # We want to capture some interesting domain metadata dynamically if present.
                    for key in ["intent", "confidence", "entities", "validation_result", "product_type", "amount", "customer_id", "risk_score", "risk_label", "compliance_passed", "blocking_rules", "decision", "extracted_product_type", "extracted_amount", "extracted_customer_id", "document_confidence"]:
                         if key in result:
                             metadata[key] = result[key]

                await audit_logger.log_event(
                    event_type=WorkflowEventType.NODE_COMPLETED,
                    run_id=run_id,
                    correlation_id=correlation_id,
                    workflow_type=state.get("workflow_type", "unknown"),
                    node=node_name,
                    status="success",
                    duration_ms=duration_ms,
                    metadata=metadata if metadata else None,
                )
                return result

            except Exception as exc:
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                await audit_logger.log_event(
                    event_type=WorkflowEventType.NODE_FAILED,
                    run_id=run_id,
                    correlation_id=correlation_id,
                    workflow_type=state.get("workflow_type", "unknown"),
                    node=node_name,
                    status="failure",
                    duration_ms=duration_ms,
                    metadata={"error": str(exc)},
                )
                raise

        return wrapper

    return decorator


def track_tool_call(tool_name: str):
    """Wraps a tool call function to emit TOOL_CALLED event."""

    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(self, *args, **kwargs):
            start_ns = time.perf_counter_ns()
            audit_logger = getattr(self, "audit", None)
            if not audit_logger:
                 return await fn(self, *args, **kwargs) # fail gracefully if no logger

            try:
                result = await fn(self, *args, **kwargs)
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                await audit_logger.log_event(
                    event_type=WorkflowEventType.TOOL_CALLED,
                    run_id="unknown",  # We don't have this in tool context easily unless we pass it
                    correlation_id="unknown",
                    workflow_type="unknown",
                    node=None,
                    status="success",
                    duration_ms=duration_ms,
                    metadata={"tool": tool_name, "output_type": type(result).__name__},
                )
                return result
            except Exception as exc:
                duration_ms = (time.perf_counter_ns() - start_ns) // 1_000_000
                await audit_logger.log_event(
                    event_type=WorkflowEventType.TOOL_CALLED,
                    run_id="unknown",
                    correlation_id="unknown",
                    workflow_type="unknown",
                    node=None,
                    status="failure",
                    duration_ms=duration_ms,
                    metadata={"tool": tool_name, "error": str(exc)},
                )
                raise

        return wrapper

    return decorator
