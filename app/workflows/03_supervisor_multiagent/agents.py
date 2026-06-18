from datetime import UTC, datetime

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.policies import CompliancePolicy
from app.observability.audit import AuditLogger, audit_node
from app.ports.customer_repository import CustomerRepository
from app.ports.llm import LLMGateway
from app.ports.risk_service import RiskScoringService

from .prompts import FinancialRequestExtraction
from .state import SupervisorWorkflowState


def make_document_agent(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM node: extract structured request data from free text."""

    @audit_node("document_agent", audit)
    async def document_agent(state: SupervisorWorkflowState) -> dict:
        raw_request = state.get("input", {}).get(
            "raw_request", state.get("raw_request", "")
        )

        try:
            result: FinancialRequestExtraction = await llm_gateway.structured_output(
                prompt=raw_request, schema=FinancialRequestExtraction
            )
            confidence = result.confidence

            return {
                "raw_request": raw_request,
                "extracted_product_type": result.product_type,
                "extracted_amount": result.amount,
                "extracted_customer_id": result.customer_id,
                "document_confidence": confidence,
                "document_ambiguous": confidence < 0.7,
                "completed_agents": ["document_agent"],
                "current_agent": "document_agent",
            }
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="document_agent")
            return {"errors": [{"code": "LLM_EXTRACTION_FAILED", "message": sanitize_error_message(e)}]}

    return document_agent


def make_load_customer_node(customer_repo: CustomerRepository, audit: AuditLogger):
    @audit_node("load_customer", audit)
    async def load_customer(state: SupervisorWorkflowState) -> dict:
        customer_id = state.get("extracted_customer_id")
        if not customer_id:
            return {
                "errors": [
                    {
                        "code": "MISSING_CUSTOMER_ID",
                        "message": "No customer ID extracted",
                    }
                ]
            }

        customer = await customer_repo.get_by_id(customer_id)
        if not customer:
            return {
                "errors": [
                    {
                        "code": "CUSTOMER_NOT_FOUND",
                        "message": "Customer not found",
                    }
                ]
            }

        out = {
            "customer": customer.model_dump(mode="json"),
            "completed_agents": ["load_customer"],
            "current_agent": "load_customer",
        }

        if state.get("document_ambiguous"):
            out["final_decision"] = "referred"

        return out

    return load_customer


def make_risk_agent(
    risk_service: RiskScoringService, llm_gateway: LLMGateway, audit: AuditLogger
):
    """Deterministic risk scoring + optional LLM explanation."""

    @audit_node("risk_agent", audit)
    async def risk_agent(state: SupervisorWorkflowState) -> dict:
        customer_data = state.get("customer")
        if not customer_data:
            return {
                "errors": [
                    {
                        "code": "MISSING_CUSTOMER_DATA",
                        "message": "No customer data available",
                    }
                ]
            }

        customer = Customer(**customer_data)

        try:
            # Deterministic scoring (fake Lambda via port)
            risk_result = risk_service.calculate(customer)

            # Optional: LLM explains the risk factors
            explanation_prompt = f"Explain the risk factors for this customer. Score: {risk_result.risk_score}, factors: {risk_result.factors}"
            explanation = await llm_gateway.generate_text(explanation_prompt)

            return {
                "risk_score": risk_result.risk_score,
                "risk_label": risk_result.risk_label,
                "risk_explanation": explanation,
                "completed_agents": ["risk_agent"],
                "current_agent": "risk_agent",
            }
        except Exception as e:
            if "timeout" in str(e).lower() or "timeout" in type(e).__name__.lower():
                return {
                    "errors": [
                        {
                            "code": "RISK_SERVICE_TIMEOUT",
                            "message": "Risk service timed out.",
                        }
                    ]
                }
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="risk_agent")
            return {"errors": [{"code": "RISK_SERVICE_ERROR", "message": sanitize_error_message(e)}]}

    return risk_agent


def make_compliance_agent(audit: AuditLogger):
    """Pure deterministic compliance check. No LLM."""

    @audit_node("compliance_agent", audit)
    async def compliance_agent(state: SupervisorWorkflowState) -> dict:
        customer_data = state.get("customer")
        if not customer_data:
            return {
                "errors": [
                    {
                        "code": "MISSING_CUSTOMER_DATA",
                        "message": "No customer data available",
                    }
                ]
            }

        try:
            customer = Customer(**customer_data)

            risk_score = state.get("risk_score", 0)
            risk_label = state.get("risk_label", "unknown")

            risk = RiskResult(
                customer_id=customer.customer_id,
                risk_score=risk_score,
                risk_label=risk_label,  # type: ignore
                factors=[],
                computed_at=datetime.now(UTC),
            )

            result = CompliancePolicy.check(customer, risk)

            out = {
                "compliance_passed": result.approved,
                "compliance_blocking_rules": result.blocking_rules,
                "completed_agents": ["compliance_agent"],
                "current_agent": "compliance_agent",
            }

            if risk_score is None or risk_score > 80:
                out["final_decision"] = "referred"

            return out
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="compliance_agent")
            return {"errors": [{"code": "COMPLIANCE_CHECK_ERROR", "message": sanitize_error_message(e)}]}

    return compliance_agent


def make_summary_agent(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM: generate final human-readable summary and decision."""

    @audit_node("summary_agent", audit)
    async def summary_agent(state: SupervisorWorkflowState) -> dict:
        # Check human decision first if available
        human_decision = state.get("human_decision", {})
        if human_decision and "approved" in human_decision:
            decision = "approved" if human_decision["approved"] else "rejected"
        else:
            decision = (
                "approved"
                if state.get("compliance_passed") and state.get("risk_score", 100) <= 80
                else "rejected"
            )

        try:
            summary_prompt = f"Summarize the decision '{decision}' for product '{state.get('extracted_product_type')}'. Risk score: {state.get('risk_score')} ({state.get('risk_label')}). Compliance passed: {state.get('compliance_passed')}. Rules: {state.get('compliance_blocking_rules')}. Explanation: {state.get('risk_explanation')}"
            summary = await llm_gateway.generate_text(summary_prompt)

            return {
                "final_summary": summary,
                "final_decision": decision,
                "completed_agents": ["summary_agent"],
                "current_agent": "summary_agent",
            }
        except Exception as e:
            import structlog
            from app.infrastructure.log_sanitizer import sanitize_error_message
            logger = structlog.get_logger("workflow_nodes")
            logger.exception("node_failed", node="summary_agent")
            return {"errors": [{"code": "SUMMARY_GENERATION_FAILED", "message": sanitize_error_message(e)}]}

    return summary_agent


def make_human_review_agent(audit: AuditLogger):
    """HITL node: pauses for human decision or reads it if resumed."""

    @audit_node("human_review_agent", audit)
    async def human_review_agent(state: SupervisorWorkflowState) -> dict:
        human_decision = state.get("human_decision")

        # If we have a decision, we just resumed!
        if human_decision is not None:
            approved = human_decision.get("approved", False)

            return {
                "routing_signal": "human_approved" if approved else "human_rejected",
                "final_decision": "approved" if approved else "rejected",
                "completed_agents": ["human_review_agent"],
                "current_agent": "human_review_agent",
            }

        # If no decision, we are about to interrupt. LangGraph does this *before* the node runs.
        # So we should never reach here in reality if interrupt_before is set. But just in case:
        return {
            "current_agent": "human_review_agent",
        }

    return human_review_agent
