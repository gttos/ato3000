from collections.abc import Callable
from typing import Any

from app.ports.llm import LLMGateway


class FakeLLMGateway(LLMGateway):
    def __init__(self):
        self.structured_responses: dict[type[Any], Callable[[str], Any] | Any] = {}
        self.text_responses: dict[str, str] = {}
        self.default_text_response = "Fake generated text."

    async def structured_output(
        self, prompt: str, schema: type[Any], **kwargs: Any
    ) -> Any:
        if schema in self.structured_responses:
            response_or_callable = self.structured_responses[schema]
            if callable(response_or_callable):
                return response_or_callable(prompt)
            return response_or_callable

        raise ValueError(f"No mock configured for schema {schema}")

    async def generate_text(self, prompt: str, **kwargs: Any) -> str:
        for key, value in self.text_responses.items():
            if key in prompt:
                return value
        return self.default_text_response

    def mock_structured_output(self, schema: type[Any], response: Any) -> None:
        """Helper for tests to set a mock response for a schema."""
        self.structured_responses[schema] = response

    def mock_text_output(self, key: str, response: str) -> None:
        """Helper for tests to set a mock text response if key is in prompt."""
        self.text_responses[key] = response
