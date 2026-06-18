import logging

import structlog

from app.infrastructure.config import settings
from app.observability.tracing import add_correlation_id


from app.infrastructure.log_filters import pii_masking_processor


def setup_logging():
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)

    processors = [
        structlog.stdlib.add_log_level,
        structlog.contextvars.merge_contextvars,
        add_correlation_id,
        pii_masking_processor,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.dict_tracebacks,
    ]

    if settings.environment == "development":
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        processors.append(structlog.processors.JSONRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


logger = structlog.get_logger()
