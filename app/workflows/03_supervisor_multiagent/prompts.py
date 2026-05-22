from pydantic import BaseModel


class FinancialRequestExtraction(BaseModel):
    product_type: str | None          # "credit_extension" | "loan" | "account_opening"
    amount: float | None
    customer_id: str | None
    confidence: float                 # 0.0 - 1.0
    reasoning: str
