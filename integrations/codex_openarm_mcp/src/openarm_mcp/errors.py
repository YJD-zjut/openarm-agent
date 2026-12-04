"""Public errors deliberately exclude input values, credentials and tracebacks."""


class AdapterError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ConfigError(AdapterError):
    def __init__(self):
        super().__init__("invalid_configuration", "Invalid adapter configuration.")


class BoundaryViolation(AdapterError):
    def __init__(self):
        super().__init__("read_only_boundary", "Operation denied by the stage 3.1 boundary.")
