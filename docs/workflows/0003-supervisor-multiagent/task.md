# Jules Prompt — Phase 5: Supervisor + Subagents (Workflow 03)

## Objective

Build workflow 03 (`03_supervisor_multiagent`): a multi-component workflow that analyzes a financial product request using a supervisor orchestrator and specialized agents/components. The key learning is **when to use LLM vs deterministic logic**.

## Context

Phases 0–4 are complete. All infrastructure (DB, queue, worker, checkpointer, HITL) is working.

This phase introduces:
- Supervisor pattern in LangGraph (conditional routing hub)
- Multiple specialized nodes/agents with clear boundaries
- Per-agent audit events
- HITL integration for ambiguous or high-risk cases

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 5**:
- **Mandatory Files to Read**: `docs/architecture.md`, `docs/jules-prompts/05_supervisor_multiagent.md`.
- **Secondary Reference Files**: `docs/design.md`, `docs/requirements.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- **Not every agent is an LLM call.** The design below must be followed.
- `compliance_agent` MUST be deterministic (use `CompliancePolicy` from domain).
- `risk_agent` MUST use deterministic score calculation + optional LLM explanation.
- `supervisor` MUST be a routing function (deterministic) not an LLM call.
- Each "agent" is a LangGraph node or subgraph — there is no separate process.
- HITL applies: if ambiguity is detected or risk > 80, pause for human review.

## Agent/Node Composition

| Node | Type | Responsibility |
|---|---|---|
| `route_to_agent` (supervisor) | Deterministic routing | Decides which agent processes next |
| `document_agent` | LLM node | Extracts structured data from free-text request |
| `risk_agent` | Deterministic + optional LLM | Calculates risk score, generates explanation |
| `compliance_agent` | Deterministic | Evaluates compliance rules (no LLM) |
| `summary_agent` | LLM | Generates final human-readable summary |
| `human_review_agent` | HITL node | Pauses for human decision |

## Files to Create/Modify

```
app/workflows/03_supervisor_multiagent/__init__.py
app/workflows/03_supervisor_multiagent/state.py    # SupervisorWorkflowState
app/workflows/03_supervisor_multiagent/agents.py   # Individual agent node factories
app/workflows/03_supervisor_multiagent/nodes.py    # Supervisor routing node
app/workflows/03_supervisor_multiagent/prompts.py  # LLM prompt templates
app/workflows/03_supervisor_multiagent/graph.py    # Full graph wiring
app/workflows/03_supervisor_multiagent/README.md
app/application/workflow_registry.py              # Register workflow 03
tests/e2e/test_workflow_03_supervisor_multiagent.py
```

## State Design

```python
# app/workflows/03_supervisor_multiagent/state.py

class SupervisorWorkflowState(BaseWorkflowState):
    # Input
    raw_request: str                        # Original free-text from user

    # Document agent output
    extracted_product_type: str | None      # "credit_extension" | "loan" | "account_opening"
    extracted_amount: float | None
    extracted_customer_id: str | None
    document_confidence: float | None       # 0.0-1.0
    document_ambiguous: bool               # True if confidence < 0.7

    # Customer data (loaded after document extraction)
    customer: dict | None

    # Risk agent output
    risk_score: int | None
    risk_label: str | None
    risk_explanation: str | None           # LLM-generated explanation

    # Compliance agent output
    compliance_passed: bool | None
    compliance_blocking_rules: list[str]

    # Supervisor routing control
    current_agent: str | None              # which agent ran last
    next_agent: str | None                 # which agent runs next (supervisor decision)
    completed_agents: Annotated[list[str], operator.add]

    # HITL
    human_decision: dict | None
    routing_signal: str | None

    # Final output
    final_summary: str | None
    final_decision: str | None             # "approved" | "rejected" | "referred"
```

## Graph Flow

```
START
  ↓
document_agent            # LLM: extract product type, amount, customer_id
  ↓
load_customer             # Deterministic: load customer from DB
  ↓
supervisor                # Routing: decide next agent based on state
  ├─ [risk_needed]      → risk_agent
  ├─ [ambiguous]        → human_review_agent (HITL)
  └─ [all_done]         → summary_agent → END

risk_agent → supervisor   # Loop back to supervisor after each agent
compliance_agent → supervisor

supervisor (second pass):
  ├─ [compliance_needed] → compliance_agent → supervisor
  ├─ [high_risk]         → human_review_agent (HITL) → END
  └─ [ready_for_summary] → summary_agent → END
```

## Supervisor Routing Logic (Deterministic)

```python
# app/workflows/03_supervisor_multiagent/nodes.py

def supervisor_route(state: SupervisorWorkflowState) -> str:
    """Pure routing function. Returns next node name."""
    completed = set(state.get("completed_agents", []))
    risk_score = state.get("risk_score")
    document_ambiguous = state.get("document_ambiguous", False)

    # If document extraction was ambiguous, escalate immediately
    if document_ambiguous and "document_agent" in completed:
        return "human_review_agent"

    # Run risk agent first (if not done)
    if "risk_agent" not in completed:
        return "risk_agent"

    # Run compliance after risk
    if "compliance_agent" not in completed:
        return "compliance_agent"

    # If high risk, pause for human review
    if risk_score is not None and risk_score > 80:
        return "human_review_agent"

    # All agents done, generate summary
    return "summary_agent"
```

## Agent Node Factories

```python
# app/workflows/03_supervisor_multiagent/agents.py

def make_document_agent(llm_gateway, audit):
    """LLM node: extract structured request data from free text."""
    def document_agent(state: SupervisorWorkflowState) -> dict:
        result = llm_gateway.extract_entities(
            state["raw_request"],
            schema=FinancialRequestExtraction
        )
        confidence = result.confidence
        return {
            "extracted_product_type": result.product_type,
            "extracted_amount": result.amount,
            "extracted_customer_id": result.customer_id,
            "document_confidence": confidence,
            "document_ambiguous": confidence < 0.7,
            "completed_agents": ["document_agent"]
        }
    return document_agent

def make_risk_agent(risk_service, llm_gateway, audit):
    """Deterministic risk scoring + optional LLM explanation."""
    def risk_agent(state: SupervisorWorkflowState) -> dict:
        customer = Customer(**state["customer"])
        # Deterministic scoring (fake Lambda via port)
        risk_result = risk_service.calculate(customer)
        # Optional: LLM explains the risk factors
        explanation = llm_gateway.generate_summary({
            "score": risk_result.risk_score,
            "factors": risk_result.factors,
            "customer_name": customer.name
        })
        return {
            "risk_score": risk_result.risk_score,
            "risk_label": risk_result.risk_label,
            "risk_explanation": explanation,
            "completed_agents": ["risk_agent"]
        }
    return risk_agent

def make_compliance_agent(audit):
    """Pure deterministic compliance check. No LLM."""
    def compliance_agent(state: SupervisorWorkflowState) -> dict:
        customer = Customer(**state["customer"])
        risk = RiskResult(
            customer_id=customer.customer_id,
            risk_score=state["risk_score"],
            risk_label=state["risk_label"],
            factors=[],
            computed_at=datetime.utcnow()
        )
        result = CompliancePolicy.check(customer, risk)
        return {
            "compliance_passed": result.approved,
            "compliance_blocking_rules": result.blocking_rules,
            "completed_agents": ["compliance_agent"]
        }
    return compliance_agent

def make_summary_agent(llm_gateway, audit):
    """LLM: generate final human-readable summary and decision."""
    def summary_agent(state: SupervisorWorkflowState) -> dict:
        decision = "approved" if state.get("compliance_passed") and state["risk_score"] <= 80 else "rejected"
        summary = llm_gateway.generate_summary({
            "product_type": state["extracted_product_type"],
            "risk_score": state["risk_score"],
            "risk_label": state["risk_label"],
            "risk_explanation": state["risk_explanation"],
            "compliance_passed": state["compliance_passed"],
            "compliance_rules": state["compliance_blocking_rules"],
            "decision": decision
        })
        return {"final_summary": summary, "final_decision": decision, "completed_agents": ["summary_agent"]}
    return summary_agent
```

## LLM Schemas

```python
# app/workflows/03_supervisor_multiagent/prompts.py

class FinancialRequestExtraction(BaseModel):
    product_type: str | None          # "credit_extension" | "loan" | "account_opening"
    amount: float | None
    customer_id: str | None
    confidence: float                 # 0.0 - 1.0
    reasoning: str
```

## Acceptance Criteria

- [ ] `POST /workflow-runs` with `workflow_type: "supervisor_multiagent"` works
- [ ] Supervisor correctly routes through all agents in order
- [ ] Compliance agent produces correct result without LLM call
- [ ] High-risk customer triggers HITL pause
- [ ] Ambiguous document extraction triggers HITL pause
- [ ] Final summary is generated by LLM with all agent results
- [ ] Each agent's events appear in the audit trail
- [ ] All tests pass

## Tests Expected

```python
# tests/e2e/test_workflow_03_supervisor_multiagent.py

def test_happy_path_low_risk_approved():
    # Clear request, known customer, low risk → approved
    ...

def test_high_risk_triggers_hitl():
    # High-risk customer → supervisor routes to human_review
    ...

def test_ambiguous_document_triggers_hitl():
    # Ambiguous free-text → document_confidence < 0.7 → human_review
    ...

def test_compliance_agent_is_deterministic():
    # CompliancePolicy is called directly, no LLM gateway involved
    ...

def test_each_agent_appears_in_audit():
    ...

def test_resume_after_hitl_completes():
    ...
```

## Documentation to Update

- `app/workflows/03_supervisor_multiagent/README.md`:
  - Explain the supervisor pattern.
  - Table: which agents are LLM vs deterministic and why.
  - Flow diagram.
- `docs/implementation-plan.md`: mark Phase 5 as complete.
