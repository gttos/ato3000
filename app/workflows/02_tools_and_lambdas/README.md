# Workflow 02: Tools, Data and Fake Lambda

This workflow evaluates a customer credit line application by pulling real data via a simulated AWS Lambda, validating compliance policies, and falling back to Human-in-the-loop if needed.

## Architecture

This workflow implements:
- **Customer Lookup**: Retrives existing DB records.
- **Risk Lambda**: Calls out to a Fake Lambda to obtain simulated risk metrics and timeouts.
- **Compliance Node**: Assesses policies based on Customer and Risk data deterministically.
- **HITL Checkpointing**: (Added in Phase 4) Pauses the workflow whenever a transaction risk score triggers a `require_human_review` decision. It stores the workflow snapshot into the `PostgresSaver` and waits for a `/workflow-runs/{run_id}/resume` trigger.
