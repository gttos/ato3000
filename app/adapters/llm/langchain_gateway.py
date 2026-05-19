from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.infrastructure.config import settings
from app.ports.llm import LLMGateway


class LangChainLLMGateway(LLMGateway):
    def __init__(self, model_name: str | None = None, api_key: str | None = None):
        # We assume OPENAI_API_KEY is available in the environment or passed directly
        self.model = ChatOpenAI(
            model=model_name or settings.openai_model,
            api_key=api_key or settings.openai_api_key,
            temperature=0,
        )

    async def structured_output(
        self, prompt: str, schema: type[Any], **kwargs: Any
    ) -> Any:
        structured_llm = self.model.with_structured_output(schema)
        messages = [HumanMessage(content=prompt)]
        if "system" in kwargs:
            messages.insert(0, SystemMessage(content=kwargs["system"]))

        result = await structured_llm.ainvoke(messages)
        return result

    async def generate_text(self, prompt: str, **kwargs: Any) -> str:
        messages = [HumanMessage(content=prompt)]
        if "system" in kwargs:
            messages.insert(0, SystemMessage(content=kwargs["system"]))

        result = await self.model.ainvoke(messages)
        return str(result.content)
