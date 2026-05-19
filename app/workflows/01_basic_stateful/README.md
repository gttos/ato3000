# Workflow 01: Basic Stateful

## Overview

This is the foundational LangGraph workflow for Ato3000. It demonstrates a synchronous execution model without background workers or complex queues. It reads an incoming message, extracts basic banking entities, validates them deterministically, and routes to either an information-gathering node or a response generator.

## Components

- **Nodes (`nodes.py`)**:
  - `classify_intent` (LLM)
  - `extract_entities` (LLM)
  - `validate_data` (Deterministic rule)
  - `ask_missing_info` (LLM)
  - `generate_response` (LLM)

- **State (`state.py`)**:
  `BasicWorkflowState` captures the progression, structured output, error logging, and standard metadata needed for execution tracking.

- **Graph (`graph.py`)**:
  Builds the `StateGraph` and adds conditional edges to route the flow appropriately after validation.

- **Prompts (`prompts.py`)**:
  System and contextual prompts mapping to our target Pydantic schemas.

## How to Test

Unit tests can run in any environment with pytest and the `FakeLLMGateway`:
```bash
pytest tests/unit/workflows/01_basic_stateful/test_nodes.py
```

Integration and E2E tests require PostgreSQL running in the `db` container:
```bash
docker-compose exec api pytest tests/e2e/test_workflow_01_basic_stateful.py
docker-compose exec api pytest tests/integration/api/test_workflow_run_routes.py
```
