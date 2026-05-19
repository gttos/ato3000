from typing import Any, Protocol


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
