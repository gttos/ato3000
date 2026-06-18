# Jules Prompt — Phase 0: Project Skeleton

## Objective

Create the complete directory structure, configuration files, and base Python modules for the Ato3000 agentic workflows lab. No workflow logic yet — this phase establishes the foundation.

## Context

Ato3000 is a Python/FastAPI/LangGraph learning lab. The architecture is:
- **Modular + Light Hexagonal** (Ports & Adapters)
- **Layers**: api → application → workflows → domain | ports → adapters | tools | infrastructure | workers | observability

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 0**:
- **Mandatory Files to Read**: `docs/requirements.md`, `docs/architecture.md`.
- **Secondary Reference Files**: `docs/design.md`, `docs/alternatives.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- Python 3.12+
- FastAPI with Pydantic v2
- pydantic-settings for config
- structlog for logging
- SQLAlchemy 2.x with asyncpg (PostgreSQL)
- langgraph >= 0.2, langchain-core
- ruff for linting (configured in pyproject.toml)
- No placeholder implementations — every file must be a real, importable Python module

## Files to Create

### Project root

```
requirements.txt
.env.example
README.md
pyproject.toml
docker-compose.yml
```

### requirements.txt must include

```
fastapi>=0.111
uvicorn[standard]
pydantic>=2.0
pydantic-settings
sqlalchemy>=2.0
asyncpg               # Async PostgreSQL support
psycopg2-binary       # Sync PostgreSQL support (needed for PostgresSaver checkpointer)
psycopg_pool          # Postgres Connection Pool for checkpointer
langgraph>=0.2
langchain-core
langchain-openai
structlog
pytest
pytest-asyncio
httpx
ruff
```

### .env.example must include

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# Database connection: Postgres inside Docker Compose
DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/ato3000

# LangGraph checkpointer DB string
CHECKPOINT_DB_URL=postgresql://postgres:postgres@db:5432/ato3000

LOG_LEVEL=INFO
WORKER_POLL_INTERVAL_SECONDS=2
WORKER_MAX_ATTEMPTS=3
ENVIRONMENT=development
```

### App modules

```
app/__init__.py
app/main.py                              # FastAPI app factory with lifespan
app/api/__init__.py
app/api/routes.py                        # Placeholder router (no endpoints yet)
app/api/schemas.py                       # Placeholder schemas
app/application/__init__.py
app/application/commands.py             # RunWorkflowCommand, ResumeWorkflowCommand
app/domain/__init__.py
app/domain/shared/__init__.py
app/domain/shared/errors.py             # WorkflowError, WorkflowErrorCode
app/domain/shared/value_objects.py      # RunId, CorrelationId, CustomerId
app/workflows/__init__.py
app/workflows/shared/__init__.py
app/workflows/shared/base_state.py      # BaseWorkflowState TypedDict
app/workflows/shared/node_result.py     # NodeResult, ToolCallRecord
app/workflows/shared/routing.py        # Common routing helpers
app/ports/__init__.py
app/ports/llm_gateway.py               # LLMGateway Protocol
app/ports/customer_repository.py        # CustomerRepository Protocol
app/ports/risk_service.py              # RiskScoringService Protocol
app/ports/compliance_service.py        # ComplianceService Protocol
app/adapters/__init__.py
app/adapters/fake/__init__.py
app/tools/__init__.py
app/infrastructure/__init__.py
app/infrastructure/config.py           # Settings (pydantic-settings)
app/infrastructure/db.py               # SQLAlchemy engine + session
app/infrastructure/logging.py          # structlog setup
app/workers/__init__.py
app/observability/__init__.py
```

### Tests

```
tests/__init__.py
tests/conftest.py                       # Shared fixtures
tests/unit/__init__.py
tests/integration/__init__.py
tests/e2e/__init__.py
```

## Key Implementations Required

### app/domain/shared/errors.py

```python
from enum import Enum
from pydantic import BaseModel
from typing import Literal, Any

class WorkflowErrorCode(str, Enum):
    CUSTOMER_NOT_FOUND = "CUSTOMER_NOT_FOUND"
    CUSTOMER_DATA_INVALID = "CUSTOMER_DATA_INVALID"
    RISK_SERVICE_TIMEOUT = "RISK_SERVICE_TIMEOUT"
    RISK_SERVICE_ERROR = "RISK_SERVICE_ERROR"
    RISK_INVALID_RESPONSE = "RISK_INVALID_RESPONSE"
    COMPLIANCE_POLICY_VIOLATION = "COMPLIANCE_POLICY_VIOLATION"
    LLM_INVALID_JSON = "LLM_INVALID_JSON"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    MISSING_REQUIRED_DATA = "MISSING_REQUIRED_DATA"
    WORKFLOW_TYPE_NOT_FOUND = "WORKFLOW_TYPE_NOT_FOUND"

class WorkflowError(BaseModel):
    code: str
    message: str
    node: str | None = None
    retryable: bool = False
    severity: Literal["info", "warning", "error", "critical"] = "error"
    metadata: dict[str, Any] = {}
```

### app/workflows/shared/base_state.py

```python
import operator
from typing import Annotated, Any
from typing_extensions import TypedDict

class BaseWorkflowState(TypedDict):
    run_id: str
    correlation_id: str
    workflow_type: str
    input: dict[str, Any]
    errors: Annotated[list[dict], operator.add]
    audit_events: Annotated[list[dict], operator.add]
    status: str
    metadata: dict[str, Any]
```

### app/infrastructure/config.py

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/ato3000"
    checkpoint_db_url: str = "postgresql://postgres:postgres@db:5432/ato3000"
    log_level: str = "INFO"
    worker_poll_interval_seconds: int = 2
    worker_max_attempts: int = 3
    environment: str = "development"

settings = Settings()
```

### Dockerfile (Root)
Create a production-grade multi-use `Dockerfile` based on `python:3.12-slim` that can run the FastAPI API, the background worker, or CLI commands:

```dockerfile
FROM python:3.12-slim

WORKDIR /workspace

# Install system dependencies (including pg_config and postgresql client libs for psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy and install python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/
COPY scripts/ ./scripts/

EXPOSE 8000

# Default command starts FastAPI API. Services override CMD as needed.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### docker-compose.yml (Root)
Configure Docker Compose orchestration for local development containing three connected systems:

```yaml
version: '3.8'

services:
  db:
    image: postgres:16-alpine
    container_name: ato3000_db
    environment:
      POSTGRES_DB: ato3000
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres -d ato3000"]
      interval: 5s
      timeout: 5s
      retries: 5

  api:
    build: .
    container_name: ato3000_api
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - OPENAI_MODEL=${OPENAI_MODEL:-gpt-4o-mini}
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/ato3000
      - CHECKPOINT_DB_URL=postgresql://postgres:postgres@db:5432/ato3000
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
      - WORKER_POLL_INTERVAL_SECONDS=${WORKER_POLL_INTERVAL_SECONDS:-2}
      - WORKER_MAX_ATTEMPTS=${WORKER_MAX_ATTEMPTS:-3}
      - ENVIRONMENT=development
    ports:
      - "8000:8000"
    volumes:
      - ./app:/workspace/app
      - ./scripts:/workspace/scripts
    depends_on:
      db:
        condition: service_healthy

  worker:
    build: .
    container_name: ato3000_worker
    command: python -m app.workers.workflow_worker
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - OPENAI_MODEL=${OPENAI_MODEL:-gpt-4o-mini}
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/ato3000
      - CHECKPOINT_DB_URL=postgresql://postgres:postgres@db:5432/ato3000
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
      - WORKER_POLL_INTERVAL_SECONDS=${WORKER_POLL_INTERVAL_SECONDS:-2}
      - WORKER_MAX_ATTEMPTS=${WORKER_MAX_ATTEMPTS:-3}
      - ENVIRONMENT=development
    volumes:
      - ./app:/workspace/app
      - ./scripts:/workspace/scripts
    depends_on:
      db:
        condition: service_healthy

volumes:
  postgres_data:
```

## Acceptance Criteria

- [ ] `docker-compose config` compiles and parses successfully.
- [ ] `python -c "from app.main import app"` imports without error locally.
- [ ] `python -c "from app.domain.shared.errors import WorkflowError"` works.
- [ ] `python -c "from app.infrastructure.config import settings"` works.
- [ ] `pytest tests/` runs (zero tests collected, no import errors).
- [ ] `ruff check app/` passes with zero errors.
- [ ] All `__init__.py` files exist in every module directory.
- [ ] `README.md` explains the project and how to set it up (including Docker instructions).

No workflow tests yet. But:
- `tests/conftest.py` should define `settings` fixture overriding `DATABASE_URL` and `CHECKPOINT_DB_URL` with a separate PostgreSQL database/schema so that tests run isolated from development data.
- One smoke test: `test_app_imports_without_error`.

## Documentation to Update

- `README.md`: project overview, setup instructions, env vars, running and operations (Docker-Only).
