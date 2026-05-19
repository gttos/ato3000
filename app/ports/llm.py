from typing import Any, Protocol


class LLMGateway(Protocol):
    """Protocol defining the interface for LLM interactions."""

    async def structured_output(
        self, prompt: str, schema: type[Any], **kwargs: Any
    ) -> Any:
        """Call LLM and return structured output matching the provided Pydantic schema."""
        ...

    async def generate_text(self, prompt: str, **kwargs: Any) -> str:
        """Call LLM and return raw text string."""
        ...
