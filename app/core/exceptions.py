"""Custom exceptions for the application."""


class OpenTofuBackendError(Exception):
    """Base exception for OpenTofu Backend."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        """Initialize exception."""
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class StateNotFoundError(OpenTofuBackendError):
    """State not found exception."""

    def __init__(self, state_id: str) -> None:
        """Initialize exception."""
        super().__init__(f"State '{state_id}' not found", status_code=404)
        self.state_id = state_id


class StateLockError(OpenTofuBackendError):
    """State lock exception."""

    def __init__(self, message: str, lock_info: dict | None = None) -> None:
        """Initialize exception."""
        super().__init__(message, status_code=423)
        self.lock_info = lock_info


class StorageError(OpenTofuBackendError):
    """Storage operation exception."""

    def __init__(self, message: str) -> None:
        """Initialize exception."""
        super().__init__(message, status_code=503)


class ValidationError(OpenTofuBackendError):
    """Validation exception."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        """Initialize exception."""
        super().__init__(message, status_code=400)
        self.details = details


class AuthenticationError(OpenTofuBackendError):
    """Authentication exception."""

    def __init__(self, message: str = "Authentication required") -> None:
        """Initialize exception."""
        super().__init__(message, status_code=401)


class AuthorizationError(OpenTofuBackendError):
    """Authorization exception."""

    def __init__(self, message: str = "Access denied") -> None:
        """Initialize exception."""
        super().__init__(message, status_code=403)


class PayloadTooLargeError(OpenTofuBackendError):
    """Payload too large exception."""

    def __init__(self, size_mb: float, max_size_mb: int) -> None:
        """Initialize exception."""
        super().__init__(
            f"Payload size {size_mb:.2f}MB exceeds maximum {max_size_mb}MB",
            status_code=413,
        )


class RateLimitError(OpenTofuBackendError):
    """Rate limit exceeded exception."""

    def __init__(self, message: str = "Rate limit exceeded") -> None:
        """Initialize exception."""
        super().__init__(message, status_code=429)


class CircuitBreakerOpenError(OpenTofuBackendError):
    """Circuit breaker open exception."""

    def __init__(self, service: str) -> None:
        """Initialize exception."""
        super().__init__(
            f"Service '{service}' is temporarily unavailable",
            status_code=503,
        )
