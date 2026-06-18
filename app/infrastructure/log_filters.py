import re
from typing import Any

# PII fields to obfuscate when found as keys in dicts
PII_KEYS = {
    # Identity
    "email", "phone", "mobile", "name", "first_name", "last_name", "full_name", 
    "date_of_birth", "dob", "ssn", "national_id", "dni", "passport_number", "tax_id", "rfc",
    # Financial
    "card_number", "credit_card", "debit_card", "account_number", "iban", "routing_number", 
    "swift_code", "cvv", "pin", "clabe", "balance", "salary", "income",
    # Security
    "password", "secret", "token", "api_key", "access_token", "refresh_token", 
    "authorization", "session_id", "cookie",
    # Address
    "address", "street", "zip_code", "postal_code"
}

# Regex patterns for values that look like PII (last line of defense)
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
CREDIT_CARD_REGEX = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
IBAN_REGEX = re.compile(r"\b[A-Z]{2}[0-9]{2}(?:[ ]?[0-9a-zA-Z]){11,28}\b")

MASK_STRING = "***MASKED***"


def _mask_value_regex(value: str) -> str:
    """Applies regex obfuscation to string values."""
    if not isinstance(value, str):
        return value

    if "@" in value:
        value = EMAIL_REGEX.sub(MASK_STRING, value)
    
    # Simple check to avoid running regex on every string unnecessarily
    if any(c.isdigit() for c in value):
        value = CREDIT_CARD_REGEX.sub(MASK_STRING, value)
        if len(value) >= 15:
            value = IBAN_REGEX.sub(MASK_STRING, value)
            
    return value


def _sanitize_data(data: Any) -> Any:
    """Recursively sanitizes dictionaries and lists."""
    if isinstance(data, dict):
        sanitized_dict = {}
        for k, v in data.items():
            if str(k).lower() in PII_KEYS:
                sanitized_dict[k] = MASK_STRING
            else:
                sanitized_dict[k] = _sanitize_data(v)
        return sanitized_dict
    elif isinstance(data, list):
        return [_sanitize_data(item) for item in data]
    elif isinstance(data, str):
        return _mask_value_regex(data)
    else:
        return data


def pii_masking_processor(logger: Any, method_name: str, event_dict: dict) -> dict:
    """Structlog processor to mask PII data in the event dictionary."""
    return _sanitize_data(event_dict)
