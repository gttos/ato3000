class RiskServiceTimeoutError(Exception):
    def __init__(self, timeout_ms: int):
        self.timeout_ms = timeout_ms
        super().__init__(f"Risk service timeout after {timeout_ms}ms")


class RiskServiceError(Exception):
    pass


class RiskInvalidResponseError(Exception):
    pass
