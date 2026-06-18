# Jules Prompt — Phase 2: Tools, DB, and Fake Lambda

## Objective

Build workflow 02 (`02_tools_and_lambdas`): a financial request processing workflow that combines LLM nodes with deterministic nodes, real database access, a fake Lambda integration, business policies, and a structured audit trail.

## Context

Phase 1 is complete. The synchronous runner, audit logger, DB, and LLMGateway exist.

This phase introduces:
- Domain entities: `Customer`, `RiskResult`, `PolicyResult`
- Domain policies: `CreditPolicy`, `CompliancePolicy` (pure functions)
- Ports: `CustomerRepository`, `RiskScoringService`, `ComplianceService`
- Adapters: `PostgreSQLCustomerRepository`, `FakeLambdaRiskScoringService`
- Tools: `CustomerLookupTool`, `RiskScoreTool`, `ComplianceTool`, `AuditTool`
- Workflow 02 with HITL routing (pause when `risk_score > 80`)
- Error handling for Lambda timeout/error in nodes

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 2**:
- **Mandatory Files to Read**: `docs/design.md`, `docs/jules-prompts/02_tools_db_fake_lambda.md`.
- **Secondary Reference Files**: `docs/architecture.md`, `docs/json-contracts.md`, `docs/alternatives.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

## Constraints

- **Fake Lambda** must be behind `RiskScoringService` port — never imported directly in nodes.
- **Domain policies** must be pure Python functions — no DB, no LLM, no infrastructure.
- **Nodes** must receive dependencies via factory functions (closure injection), never via global imports.
- **HITL** in this phase: just set `routing_signal = "require_human_review"` and `status = "waiting_for_human_review"`. Real pause/resume comes in Phase 4.
- **PostgreSQL customer seed data** must be created by a migration/seed script.

## Files to Create/Modify

```
app/domain/credit_review/__init__.py
app/domain/credit_review/entities.py       # Customer, RiskResult, PolicyResult
app/domain/credit_review/policies.py       # CreditPolicy.evaluate(), CompliancePolicy.check()
app/domain/credit_review/services.py       # Domain service signatures (pure)
app/ports/customer_repository.py           # CustomerRepository Protocol
app/ports/risk_service.py                  # RiskScoringService Protocol
app/ports/compliance_service.py            # ComplianceService Protocol
app/adapters/db/models.py                  # + CustomerModel
app/adapters/db/customer_repo.py           # PostgreSQLCustomerRepository
app/adapters/aws/__init__.py
app/adapters/aws/fake_lambda.py            # FakeLambdaRiskScoringService
app/adapters/fake/fake_customer_repo.py    # In-memory, for tests
app/tools/customer_tool.py                 # CustomerLookupTool
app/tools/risk_tool.py                     # RiskScoreTool
app/tools/compliance_tool.py              # ComplianceTool
app/tools/fake_lambda_tool.py             # FakeLambdaTool
app/tools/audit_tool.py                   # AuditTool
app/workflows/02_tools_and_lambdas/state.py
app/workflows/02_tools_and_lambdas/nodes.py
app/workflows/02_tools_and_lambdas/policies.py   # Workflow routing policies
app/workflows/02_tools_and_lambdas/graph.py
app/workflows/02_tools_and_lambdas/README.md
scripts/seed_db.py                          # Seed customer data
tests/unit/domain/test_credit_policy.py
tests/unit/domain/test_compliance_policy.py
tests/unit/adapters/test_fake_lambda.py
tests/unit/tools/test_customer_tool.py
tests/integration/adapters/test_customer_repository.py
tests/e2e/test_workflow_02_tools_and_lambdas.py
```

## Domain Entities

```python
# app/domain/credit_review/entities.py

class Customer(BaseModel):
    customer_id: str
    name: str
    monthly_income: float
    current_debt: float
    credit_history_months: int
    missed_payments_last_12m: int
    status: Literal["active", "inactive", "blocked"]

    @property
    def debt_ratio(self) -> float:
        if self.monthly_income == 0:
            return 1.0
        return self.current_debt / self.monthly_income

class RiskResult(BaseModel):
    customer_id: str
    risk_score: int              # 0-100
    risk_label: Literal["low", "medium", "high", "very_high"]
    factors: list[dict]
    computed_at: datetime

class PolicyResult(BaseModel):
    approved: bool
    reason: str
    conditions: list[str] = []  # e.g. ["requires_collateral"]
    blocking_rules: list[str] = []
```

## Domain Policies

```python
# app/domain/credit_review/policies.py

class CreditPolicy:
    DEBT_RATIO_LIMIT = 0.80
    MIN_CREDIT_HISTORY_MONTHS = 6
    MAX_MISSED_PAYMENTS = 3

    @classmethod
    def evaluate(cls, customer: Customer, risk: RiskResult) -> PolicyResult:
        blocking_rules = []
        if customer.debt_ratio > cls.DEBT_RATIO_LIMIT:
            blocking_rules.append("DEBT_RATIO_EXCEEDED")
        if customer.credit_history_months < cls.MIN_CREDIT_HISTORY_MONTHS:
            blocking_rules.append("INSUFFICIENT_CREDIT_HISTORY")
        if customer.missed_payments_last_12m > cls.MAX_MISSED_PAYMENTS:
            blocking_rules.append("EXCESSIVE_MISSED_PAYMENTS")
        if customer.status != "active":
            blocking_rules.append("CUSTOMER_NOT_ACTIVE")
        approved = len(blocking_rules) == 0
        return PolicyResult(
            approved=approved,
            reason="POLICY_PASSED" if approved else "POLICY_FAILED",
            blocking_rules=blocking_rules
        )

class CompliancePolicy:
    @classmethod
    def check(cls, customer: Customer, risk: RiskResult) -> PolicyResult:
        blocking_rules = []
        if risk.risk_score > 90:
            blocking_rules.append("RISK_SCORE_TOO_HIGH_FOR_AUTO_APPROVAL")
        if customer.status == "blocked":
            blocking_rules.append("CUSTOMER_BLOCKED_BY_COMPLIANCE")
        approved = len(blocking_rules) == 0
        return PolicyResult(
            approved=approved,
            reason="COMPLIANCE_PASSED" if approved else "COMPLIANCE_FAILED",
            blocking_rules=blocking_rules
        )
```

## Fake Lambda Adapter

```python
# app/adapters/aws/fake_lambda.py

class FakeLambdaRiskScoringService:
    """Simulates an AWS Lambda call for risk scoring."""

    def calculate(self, customer: Customer, context: dict | None = None) -> RiskResult:
        ctx = context or {}

        if ctx.get("simulate_timeout"):
            raise RiskServiceTimeoutError(timeout_ms=3000)
        if ctx.get("simulate_error"):
            raise RiskServiceError("Lambda internal error: service unavailable")
        if ctx.get("simulate_invalid_response"):
            raise RiskInvalidResponseError("Lambda returned unparseable JSON")

        score = self._compute_score(customer)
        label = self._label(score)
        return RiskResult(
            customer_id=customer.customer_id,
            risk_score=score,
            risk_label=label,
            factors=self._factors(customer),
            computed_at=datetime.utcnow()
        )

    def _compute_score(self, customer: Customer) -> int:
        score = 0
        score += int(customer.debt_ratio * 50)
        score += min(20, customer.missed_payments_last_12m * 5)
        score += max(0, 20 - customer.credit_history_months // 3)
        return min(100, score)

    def _label(self, score: int) -> str:
        if score <= 30: return "low"
        if score <= 60: return "medium"
        if score <= 80: return "high"
        return "very_high"
```

## Workflow 02 Nodes

```python
# app/workflows/02_tools_and_lambdas/nodes.py

def make_load_customer_node(customer_repo, audit):
    def load_customer(state: ToolsWorkflowState) -> dict:
        customer_id = state["input"].get("customer_id")
        if not customer_id:
            return {"errors": [WorkflowError(code="MISSING_REQUIRED_DATA", ...).dict()], "routing_signal": "missing_info"}
        customer = customer_repo.get_by_id(customer_id)
        if customer is None:
            return {"errors": [WorkflowError(code="CUSTOMER_NOT_FOUND", ...).dict()], "routing_signal": "missing_info"}
        return {"customer": customer.model_dump(), "routing_signal": None}
    return load_customer

def make_calculate_risk_node(risk_service, audit):
    def calculate_risk(state: ToolsWorkflowState) -> dict:
        # Retry up to 2 times on retryable errors
        customer = Customer(**state["customer"])
        for attempt in range(1, 3):
            try:
                result = risk_service.calculate(customer)
                return {"risk_result": result.model_dump()}
            except RiskServiceTimeoutError as e:
                if attempt == 2:
                    return {"errors": [WorkflowError(code="RISK_SERVICE_TIMEOUT", retryable=True, ...).dict()], "routing_signal": "error"}
    return calculate_risk

def make_check_compliance_node(audit):
    def check_compliance(state: ToolsWorkflowState) -> dict:
        customer = Customer(**state["customer"])
        risk = RiskResult(**state["risk_result"])
        credit_result = CreditPolicy.evaluate(customer, risk)
        compliance_result = CompliancePolicy.check(customer, risk)

        if risk.risk_score > 80:
            return {"routing_signal": "require_human_review", "policy_result": credit_result.model_dump()}
        if not credit_result.approved or not compliance_result.approved:
            return {"routing_signal": "rejected", "policy_result": credit_result.model_dump()}
        return {"routing_signal": "approved", "policy_result": credit_result.model_dump()}
    return check_compliance
```

## Graph Wiring

```
START → load_customer → classify_intent → extract_requested_action →
        validate_customer_data → calculate_risk → check_compliance →
  [missing_info]          → ask_missing_info → END
  [require_human_review]  → require_human_review_node → END
  [rejected]              → generate_rejection_summary → END
  [approved]              → generate_manager_summary → END
```

## Seed Script

```python
# scripts/seed_db.py
# Creates customers:
# C001: low risk (debt_ratio=0.2, no missed payments, 48 months history)
# C002: medium risk (debt_ratio=0.5, 1 missed payment)
# C003: high risk → triggers HITL (debt_ratio=0.85, 2 missed payments) → risk_score > 80
# C004: inactive customer → compliance block
```

## Acceptance Criteria

- [ ] `POST /workflow-runs` with `customer_id: "C001"` completes with `decision: "approved"`
- [ ] `POST /workflow-runs` with `customer_id: "C003"` pauses with `status: "waiting_for_human_review"`
- [ ] `POST /workflow-runs` with `customer_id: "UNKNOWN"` fails with `CUSTOMER_NOT_FOUND` error
- [ ] Fake Lambda timeout is caught, error is in `run.errors`
- [ ] Audit trail has all node events
- [ ] All domain policy tests are pure (no mocks needed)
- [ ] All unit, integration, and e2e tests pass

## Tests Expected

### Unit — domain policies

```python
def test_credit_policy_approves_low_debt_ratio(): ...
def test_credit_policy_rejects_high_debt_ratio(): ...
def test_credit_policy_rejects_inactive_customer(): ...
def test_compliance_policy_blocks_very_high_risk(): ...
def test_compliance_policy_passes_medium_risk(): ...
```

### Unit — fake Lambda

```python
def test_fake_lambda_returns_low_score_for_good_customer(): ...
def test_fake_lambda_raises_timeout_error(): ...
def test_fake_lambda_raises_service_error(): ...
def test_fake_lambda_score_is_deterministic(): ...
```

### Integration — customer repository

```python
def test_get_existing_customer(): ...
def test_get_nonexistent_customer_returns_none(): ...
def test_seed_data_loaded_correctly(): ...
```

### E2E — workflow 02

```python
def test_workflow_02_happy_path_approved(): ...
def test_workflow_02_high_risk_pauses_for_human_review(): ...
def test_workflow_02_unknown_customer_fails(): ...
def test_workflow_02_lambda_timeout_handled(): ...
def test_workflow_02_audit_trail_complete(): ...
```

## Documentation to Update

- `app/workflows/02_tools_and_lambdas/README.md`: explain nodes, fake Lambda, policies, HITL.
- `docs/implementation-plan.md`: mark Phase 2 as complete.
