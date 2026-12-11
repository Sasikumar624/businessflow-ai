"""Small API error type used for consistent JSON auth failures."""


class ApiError(Exception):
    """An expected client-facing API failure without internal details."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
