from datetime import datetime, UTC

from app.domain.credit_review.entities import Customer, RiskResult
from app.domain.credit_review.policies import CompliancePolicy
from app.observability.audit import AuditLogger
from app.ports.customer_repository import CustomerRepository
from app.ports.llm import LLMGateway
from app.ports.risk_service import RiskScoringService
from .prompts import FinancialRequestExtraction
from .state import SupervisorWorkflowState


def make_document_agent(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM node: extract structured request data from free text."""
    async def document_agent(state: SupervisorWorkflowState) -> dict:
        raw_request = state.get("input", {}).get("raw_request", state.get("raw_request", ""))

        result: FinancialRequestExtraction = await llm_gateway.structured_output(
            prompt=raw_request,
            schema=FinancialRequestExtraction
        )

        confidence = result.confidence

        await audit.log_event(
            run_id=state["run_id"],
            correlation_id=state["correlation_id"],
            workflow_type=state["workflow_type"],
            event_type="agent.document_agent.completed",
            node="document_agent",
            metadata={
                "product_type": result.product_type,
                "amount": result.amount,
                "customer_id": result.customer_id,
                "confidence": confidence,
            }
        )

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
    return document_agent


def make_load_customer_node(customer_repo: CustomerRepository, audit: AuditLogger):
    async def load_customer(state: SupervisorWorkflowState) -> dict:
        customer_id = state.get("extracted_customer_id")
        if not customer_id:
            await audit.log_event(
                run_id=state["run_id"],
                correlation_id=state["correlation_id"],
                workflow_type=state["workflow_type"],
                event_type="agent.load_customer.failed",
                node="load_customer",
                metadata={"error": "No customer ID extracted"}
            )
            return {"errors": [{"code": "MISSING_CUSTOMER_ID", "message": "No customer ID extracted"}]}

        customer = await customer_repo.get_by_id(customer_id)
        if not customer:
            await audit.log_event(
                run_id=state["run_id"],
                correlation_id=state["correlation_id"],
                workflow_type=state["workflow_type"],
                event_type="agent.load_customer.failed",
                node="load_customer",
                metadata={"error": f"Customer {customer_id} not found"}
            )
            return {"errors": [{"code": "CUSTOMER_NOT_FOUND", "message": f"Customer {customer_id} not found"}]}

        await audit.log_event(
            run_id=state["run_id"],
            correlation_id=state["correlation_id"],
            workflow_type=state["workflow_type"],
            event_type="agent.load_customer.completed",
            node="load_customer",
            metadata={"customer_id": customer_id}
        )

        out = {
            "customer": customer.model_dump(mode="json"),
            "completed_agents": ["load_customer"],
            "current_agent": "load_customer",
        }

        if state.get("document_ambiguous"):
            out["final_decision"] = "referred"

        return out
    return load_customer


def make_risk_agent(risk_service: RiskScoringService, llm_gateway: LLMGateway, audit: AuditLogger):
    """Deterministic risk scoring + optional LLM explanation."""
    async def risk_agent(state: SupervisorWorkflowState) -> dict:
        customer_data = state.get("customer")
        if not customer_data:
            return {"errors": [{"code": "MISSING_CUSTOMER_DATA", "message": "No customer data available"}]}

        customer = Customer(**customer_data)

        try:
            # Deterministic scoring (fake Lambda via port)
            risk_result = risk_service.calculate(customer)

            # Optional: LLM explains the risk factors
            explanation_prompt = f"Explain the risk factors for customer {customer.name}. Score: {risk_result.risk_score}, factors: {risk_result.factors}"
            explanation = await llm_gateway.generate_text(explanation_prompt)

            await audit.log_event(
                run_id=state["run_id"],
                correlation_id=state["correlation_id"],
                workflow_type=state["workflow_type"],
                event_type="agent.risk_agent.completed",
                node="risk_agent",
                metadata={
                    "risk_score": risk_result.risk_score,
                    "risk_label": risk_result.risk_label,
                }
            )

            return {
                "risk_score": risk_result.risk_score,
                "risk_label": risk_result.risk_label,
                "risk_explanation": explanation,
                "completed_agents": ["risk_agent"],
                "current_agent": "risk_agent",
            }
        except Exception as e:
            await audit.log_event(
                run_id=state["run_id"],
                correlation_id=state["correlation_id"],
                workflow_type=state["workflow_type"],
                event_type="agent.risk_agent.failed",
                node="risk_agent",
                metadata={"error": str(e)}
            )

            if "timeout" in str(e).lower() or "timeout" in type(e).__name__.lower():
                 return {"errors": [{"code": "RISK_SERVICE_TIMEOUT", "message": "Risk service timed out."}]}
            return {"errors": [{"code": "RISK_SERVICE_ERROR", "message": str(e)}]}

    return risk_agent


def make_compliance_agent(audit: AuditLogger):
    """Pure deterministic compliance check. No LLM."""
    async def compliance_agent(state: SupervisorWorkflowState) -> dict:
        customer_data = state.get("customer")
        if not customer_data:
            return {"errors": [{"code": "MISSING_CUSTOMER_DATA", "message": "No customer data available"}]}

        customer = Customer(**customer_data)

        risk_score = state.get("risk_score", 0)
        risk_label = state.get("risk_label", "unknown")

        risk = RiskResult(
            customer_id=customer.customer_id,
            risk_score=risk_score,
            risk_label=risk_label, # type: ignore
            factors=[],
            computed_at=datetime.now(UTC)
        )

        result = CompliancePolicy.check(customer, risk)

        await audit.log_event(
            run_id=state["run_id"],
            correlation_id=state["correlation_id"],
            workflow_type=state["workflow_type"],
            event_type="agent.compliance_agent.completed",
            node="compliance_agent",
            metadata={
                "compliance_passed": result.approved,
                "blocking_rules": result.blocking_rules,
            }
        )

        out = {
            "compliance_passed": result.approved,
            "compliance_blocking_rules": result.blocking_rules,
            "completed_agents": ["compliance_agent"],
            "current_agent": "compliance_agent",
        }

        if risk_score is None or risk_score > 80:
            out["final_decision"] = "referred"

        return out
    return compliance_agent


def make_summary_agent(llm_gateway: LLMGateway, audit: AuditLogger):
    """LLM: generate final human-readable summary and decision."""
    async def summary_agent(state: SupervisorWorkflowState) -> dict:
        # Check human decision first if available
        human_decision = state.get("human_decision", {})
        if human_decision and "approved" in human_decision:
             decision = "approved" if human_decision["approved"] else "rejected"
        else:
            decision = "approved" if state.get("compliance_passed") and state.get("risk_score", 100) <= 80 else "rejected"

        summary_prompt = f"Summarize the decision '{decision}' for product '{state.get('extracted_product_type')}'. Risk score: {state.get('risk_score')} ({state.get('risk_label')}). Compliance passed: {state.get('compliance_passed')}. Rules: {state.get('compliance_blocking_rules')}. Explanation: {state.get('risk_explanation')}"
        summary = await llm_gateway.generate_text(summary_prompt)

        await audit.log_event(
            run_id=state["run_id"],
            correlation_id=state["correlation_id"],
            workflow_type=state["workflow_type"],
            event_type="agent.summary_agent.completed",
            node="summary_agent",
            metadata={
                "decision": decision,
            }
        )

        return {
            "final_summary": summary,
            "final_decision": decision,
            "completed_agents": ["summary_agent"],
            "current_agent": "summary_agent",
        }
    return summary_agent


def make_human_review_agent(audit: AuditLogger):
    """HITL node: pauses for human decision or reads it if resumed."""
    async def human_review_agent(state: SupervisorWorkflowState) -> dict:
        human_decision = state.get("human_decision")

        # If we have a decision, we just resumed!
        if human_decision is not None:
            approved = human_decision.get("approved", False)

            await audit.log_event(
                run_id=state["run_id"],
                correlation_id=state["correlation_id"],
                workflow_type=state["workflow_type"],
                event_type="agent.human_review_agent.resumed",
                node="human_review_agent",
                metadata={"decision": "approved" if approved else "rejected"}
            )

            return {
                "routing_signal": "human_approved" if approved else "human_rejected",
                "final_decision": "approved" if approved else "rejected",
                "completed_agents": ["human_review_agent"],
                "current_agent": "human_review_agent",
            }

        # If no decision, we are about to interrupt. LangGraph does this *before* the node runs.
        # So we should never reach here in reality if interrupt_before is set. But just in case:
        await audit.log_event(
            run_id=state["run_id"],
            correlation_id=state["correlation_id"],
            workflow_type=state["workflow_type"],
            event_type="agent.human_review_agent.interrupted",
            node="human_review_agent",
            metadata={}
        )
        return {
            "current_agent": "human_review_agent",
        }
    return human_review_agent
