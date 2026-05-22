from typing import Any

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.exceptions import RiskServiceTimeoutError
from app.domain.credit_review.policies import CompliancePolicy, CreditPolicy
from app.domain.shared.errors import WorkflowError
from app.observability.audit import AuditLogger, audit_node
from app.ports.customer_repository import CustomerRepository
from app.ports.risk_service import RiskScoringService

from .state import ToolsWorkflowState


def make_load_customer_node(customer_repo: CustomerRepository, audit: AuditLogger):
    @audit_node("load_customer", audit)
    async def load_customer(state: ToolsWorkflowState) -> dict[str, Any]:
        customer_id = state.get("customer_id") or state.get("input", {}).get(
            "customer_id"
        )
        if not customer_id:
            return {
                "errors": [
                    WorkflowError(
                        code="MISSING_REQUIRED_DATA", message="Missing customer_id"
                    ).model_dump()
                ],
                "routing_signal": "missing_info",
            }

        customer = await customer_repo.get_by_id(customer_id)
        if customer is None:
            return {
                "errors": [
                    WorkflowError(
                        code="CUSTOMER_NOT_FOUND",
                        message=f"Customer {customer_id} not found",
                    ).model_dump()
                ],
                "routing_signal": "missing_info",
            }

        return {"customer": customer.model_dump(mode="json"), "routing_signal": None}

    return load_customer


def make_calculate_risk_node(risk_service: RiskScoringService, audit: AuditLogger):
    @audit_node("calculate_risk", audit)
    async def calculate_risk(state: ToolsWorkflowState) -> dict[str, Any]:
        if not state.get("customer"):
            return {
                "errors": [
                    WorkflowError(
                        code="MISSING_CUSTOMER_DATA", message="Customer data is missing"
                    ).model_dump()
                ]
            }

        customer = Customer(**state["customer"])

        for attempt in range(1, 3):
            try:
                result = risk_service.calculate(customer)
                return {"risk_result": result.model_dump(mode="json")}
            except RiskServiceTimeoutError:
                if attempt == 2:
                    return {
                        "errors": [
                            WorkflowError(
                                code="RISK_SERVICE_TIMEOUT",
                                message="Lambda timeout",
                                retryable=True,
                                severity="warning",
                            ).model_dump()
                        ],
                        "routing_signal": "error",
                    }

        return {"routing_signal": "error"}

    return calculate_risk


def make_check_compliance_node(audit: AuditLogger):
    @audit_node("check_compliance", audit)
    async def check_compliance(state: ToolsWorkflowState) -> dict[str, Any]:
        customer = Customer(**state["customer"])
        risk = RiskResult(**state["risk_result"])

        credit_result = CreditPolicy.evaluate(customer, risk)
        compliance_result = CompliancePolicy.check(customer, risk)

        if risk.risk_score > 80:
            return {
                "routing_signal": "require_human_review",
                "policy_result": credit_result.model_dump(mode="json"),
                "status": "waiting_for_human_review",
                "decision": "human_review",
            }

        if not credit_result.approved or not compliance_result.approved:
            return {
                "routing_signal": "rejected",
                "policy_result": credit_result.model_dump(mode="json"),
                "decision": "rejected",
            }

        return {
            "routing_signal": "approved",
            "policy_result": credit_result.model_dump(mode="json"),
            "decision": "approved",
        }

    return check_compliance


def make_require_human_review_node(audit: AuditLogger):
    @audit_node("require_human_review", audit)
    async def require_human_review(state: ToolsWorkflowState) -> dict[str, Any]:
        human_decision = state.get("human_decision")
        if human_decision:
            approved = human_decision.get("approved")
            return {
                "routing_signal": "human_approved" if approved else "human_rejected",
                "status": "completed",
            }
        return {"decision": "human_review", "status": "waiting_for_human_review"}

    return require_human_review


def make_generate_rejection_summary_node(audit: AuditLogger):
    @audit_node("generate_rejection_summary", audit)
    async def generate_rejection_summary(state: ToolsWorkflowState) -> dict[str, Any]:
        return {"decision": "rejected", "status": "completed"}

    return generate_rejection_summary


def make_generate_manager_summary_node(audit: AuditLogger):
    @audit_node("generate_manager_summary", audit)
    async def generate_manager_summary(state: ToolsWorkflowState) -> dict[str, Any]:
        return {"decision": "approved", "status": "completed"}

    return generate_manager_summary


def make_ask_missing_info_node(audit: AuditLogger):
    @audit_node("ask_missing_info", audit)
    async def ask_missing_info(state: ToolsWorkflowState) -> dict[str, Any]:
        return {"decision": "error_missing_info"}

    return ask_missing_info
