import importlib

from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.observability.audit import AuditLogger
from app.ports.llm import LLMGateway


class WorkflowRegistry:
    def __init__(
        self,
        llm_gateway: LLMGateway,
        audit_logger: AuditLogger,
        session: AsyncSession | None = None,
    ):
        self.llm_gateway = llm_gateway
        self.audit_logger = audit_logger
        self.session = session

    def get_graph(self, workflow_type: str) -> CompiledStateGraph:
        if workflow_type == "basic_stateful":
            module = importlib.import_module("app.workflows.01_basic_stateful.graph")
            return module.create_graph(self.llm_gateway, self.audit_logger)

        if workflow_type == "tools_and_lambdas":
            if not self.session:
                raise ValueError(
                    "AsyncSession is required for tools_and_lambdas workflow"
                )
            from app.adapters.aws.fake_lambda import FakeLambdaRiskScoringService
            from app.adapters.db.customer_repo import PostgreSQLCustomerRepository
            from app.infrastructure.checkpointer import get_checkpointer
            from app.infrastructure.config import settings

            customer_repo = PostgreSQLCustomerRepository(self.session)
            risk_service = FakeLambdaRiskScoringService()

            checkpoint_url = settings.checkpoint_db_url
            bind = self.session.bind
            if bind and hasattr(bind, "url") and "ato3000_test" in str(bind.url):
                checkpoint_url = settings.checkpoint_db_url.replace(
                    "/ato3000", "/ato3000_test"
                )

            checkpointer = get_checkpointer(checkpoint_url)

            module = importlib.import_module("app.workflows.02_tools_and_lambdas.graph")
            return module.build_tools_and_lambdas_graph(
                customer_repo=customer_repo,
                risk_service=risk_service,
                audit=self.audit_logger,
                checkpointer=checkpointer,
            )

        if workflow_type == "supervisor_multiagent":
            if not self.session:
                raise ValueError(
                    "AsyncSession is required for supervisor_multiagent workflow"
                )
            from app.adapters.aws.fake_lambda import FakeLambdaRiskScoringService
            from app.adapters.db.customer_repo import PostgreSQLCustomerRepository
            from app.infrastructure.checkpointer import get_checkpointer
            from app.infrastructure.config import settings

            customer_repo = PostgreSQLCustomerRepository(self.session)
            risk_service = FakeLambdaRiskScoringService()

            checkpoint_url = settings.checkpoint_db_url
            bind = self.session.bind
            if bind and hasattr(bind, "url") and "ato3000_test" in str(bind.url):
                checkpoint_url = settings.checkpoint_db_url.replace(
                    "/ato3000", "/ato3000_test"
                )

            checkpointer = get_checkpointer(checkpoint_url)

            module = importlib.import_module(
                "app.workflows.03_supervisor_multiagent.graph"
            )
            return module.build_supervisor_multiagent_graph(
                customer_repo=customer_repo,
                risk_service=risk_service,
                llm_gateway=self.llm_gateway,
                audit=self.audit_logger,
                checkpointer=checkpointer,
            )

        if workflow_type == "holistic_insight":
            module = importlib.import_module(
                "app.workflows.04_holistic_insight.graph"
            )
            return module.build_holistic_insight_graph(
                llm_gateway=self.llm_gateway,
                audit=self.audit_logger,
            )

        raise ValueError(f"Unknown workflow type: {workflow_type}")


