import threading
from collections import defaultdict


class WorkflowMetrics:
    """Thread-safe in-memory metrics. Replace with Prometheus in production."""

    def __init__(self):
        self._lock = threading.Lock()
        self._run_counts: dict[str, int] = defaultdict(int)  # workflow_type → count
        self._node_durations: dict[str, list[int]] = defaultdict(list)  # node → [ms]
        self._hitl_count: int = 0
        self._error_count: int = 0

    def record_run(self, workflow_type: str) -> None:
        with self._lock:
            self._run_counts[workflow_type] += 1

    def record_node_duration(self, node: str, duration_ms: int) -> None:
        with self._lock:
            self._node_durations[node].append(duration_ms)

    def record_hitl(self) -> None:
        with self._lock:
            self._hitl_count += 1

    def record_error(self) -> None:
        with self._lock:
            self._error_count += 1

    def summary(self) -> dict:
        """Returns a dict suitable for a /metrics endpoint."""
        with self._lock:
            return {
                "run_counts": dict(self._run_counts),
                "node_durations": dict(self._node_durations),
                "hitl_count": self._hitl_count,
                "error_count": self._error_count,
            }


metrics = WorkflowMetrics()
