from pydantic import BaseModel


class IntentClassification(BaseModel):
    intent: str
    confidence: float
    reasoning: str


class EntityExtraction(BaseModel):
    customer_id: str | None = None
    action: str | None = None
    amount: float | None = None
    missing_fields: list[str] = []


INTENT_PROMPT = """
You are an intent classifier for a banking assistant.
Classify the intent of the following user message.
Possible intents are: "credit_review", "general_inquiry", "complaint".

Message: {message}
"""

EXTRACTION_PROMPT = """
You are an entity extractor for a banking assistant.
Extract relevant entities from the user message.
Pay special attention to `customer_id` (usually a number like "12345"), `action` (like "increase_limit", "check_status"), and `amount` (numbers).
If an entity is not found, leave it as None.
Also populate the `missing_fields` array if `customer_id` is not present.

Message: {message}
"""

MISSING_INFO_PROMPT = """
The user is trying to perform an action but is missing required information.
The missing fields are: {missing_fields}.
The user message was: {message}

Generate a polite response asking the user to provide the missing information.
"""

GENERATE_RESPONSE_PROMPT = """
The user has provided all required information.
User message: {message}
Extracted entities: {entities}
Intent: {intent}

Generate a final, helpful response acknowledging their request and confirming action based on the extracted entities.
"""
