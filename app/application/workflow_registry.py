import importlib

from langgraph.graph.state import CompiledStateGraph

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway


class WorkflowRegistry:
    def __init__(self, llm_gateway: LLMGateway, audit_logger: AuditLogger):
        self.llm_gateway = llm_gateway
        self.audit_logger = audit_logger

    def get_graph(self, workflow_type: str) -> CompiledStateGraph:
        if workflow_type == "basic_stateful":
            module = importlib.import_module("app.workflows.01_basic_stateful.graph")
            return module.create_graph(self.llm_gateway, self.audit_logger)

        raise ValueError(f"Unknown workflow type: {workflow_type}")
