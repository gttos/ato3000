import contextvars

_correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="unknown"
)


def set_correlation_id(cid: str) -> None:
    _correlation_id.set(cid)


def get_correlation_id() -> str:
    return _correlation_id.get()


def add_correlation_id(logger, method, event_dict):
    """structlog processor: inject correlation_id into every log entry."""
    event_dict["correlation_id"] = get_correlation_id()
    return event_dict
