def sanitize_error_message(exc: Exception) -> str:
    """
    Extracts only the exception type and a generic message.
    
    NEVER includes the full str(e) as it might contain:
    - SQL queries with parameters (emails, IDs)
    - URLs with sensitive tokens
    - Raw user request data
    
    The full stack trace should be logged internally via logger.exception().
    """
    error_type = type(exc).__name__
    return f"{error_type}: Internal processing error"


def safe_error_metadata(exc: Exception) -> dict:
    """
    Safe metadata extraction for audit logs and workflow error states.
    
    Includes: error type, module where it occurred.
    Excludes: str(e), traceback, arguments.
    """
    return {
        "error_type": type(exc).__name__,
        "error_module": type(exc).__module__,
    }
