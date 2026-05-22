# Supervisor Multi-Agent Workflow (Phase 5)

## Overview

Workflow 03 (`supervisor_multiagent`) analyzes a financial product request utilizing a supervisor routing orchestrator and a network of specialized sub-agents. It demonstrates the pattern of conditional routing combined with both LLM-driven components and purely deterministic logic.

## Architecture & Agents

The workflow operates under a Light Hexagonal Architecture. Agents are implemented as LangGraph nodes that encapsulate isolated logic responsibilities.

| Agent | Type | Responsibility | Justification |
| --- | --- | --- | --- |
| **`supervisor`** | Deterministic Routing | Decides which agent processes next. | Ensures a strictly predictable sequence and adherence to routing rules without relying on an LLM to "choose" boundaries correctly. |
| **`document_agent`** | LLM Extraction | Extracts structured financial parameters (e.g., amount, product type) from unstructured user text. | Only an LLM can understand arbitrary human language and map it to our structured `FinancialRequestExtraction` Pydantic model. |
| **`load_customer`** | Deterministic | Loads customer data from the database. | Direct database operations must be secure, fast, and 100% reliable. Using an LLM to query the database is unpredictable and risky. |
| **`risk_agent`** | Deterministic + LLM | Computes a quantitative risk score (deterministic via AWS Lambda proxy), then uses an LLM to generate a readable explanation. | The numeric score must be calculated consistently according to business logic. The LLM simply translates that calculation into human-readable text. |
| **`compliance_agent`** | Deterministic | Applies boolean compliance rules (e.g., blocking thresholds). | Compliance requires absolute precision; LLM hallucinations are not permitted to override strict compliance guidelines. |
| **`human_review_agent`** | HITL | Pauses execution to wait for a human supervisor's decision. | Requires human judgment. Uses LangGraph's `interrupt_before` functionality to halt execution reliably. |
| **`summary_agent`** | LLM Synthesis | Summarizes the outputs of all agents into a finalized decision and explanation. | The LLM effectively merges all the disparate data pieces (risk factors, compliance, scores) into a single cohesive response. |

## Workflow Diagram

```mermaid
flowchart TD
    START --> document_agent
    document_agent --> load_customer
    load_customer --> supervisor

    supervisor -->|risk_needed| risk_agent
    risk_agent --> supervisor

    supervisor -->|compliance_needed| compliance_agent
    compliance_agent --> supervisor

    supervisor -->|ambiguous_or_high_risk| human_review_agent
    human_review_agent --> supervisor

    supervisor -->|all_done| summary_agent
    summary_agent --> END

    supervisor -->|error| END
```
