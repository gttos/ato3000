from typing import Any

from langchain_core.tools import BaseTool
from pydantic import Field

from app.observability.audit import track_tool_call


class CustomerLookupTool(BaseTool):
    name: str = "customer_lookup"
    description: str = "Look up a customer by their ID to get their details."

    customer_repo: Any = Field(exclude=True)
    audit: Any = Field(exclude=True)

    def _run(self, customer_id: str) -> dict[str, Any] | str:
        raise NotImplementedError("Use _arun instead")

    @track_tool_call("customer_lookup")
    async def _arun(self, customer_id: str) -> dict[str, Any] | str:
        customer = await self.customer_repo.get_by_id(customer_id)
        if not customer:
            return "CUSTOMER_NOT_FOUND"

        return customer.model_dump()
