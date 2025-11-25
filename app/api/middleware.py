"""FastAPI middleware."""

import base64
import logging
import time
import uuid
from collections.abc import Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.infrastructure import db_provider
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for logging all requests and responses."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and log details.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler
        """
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        start_time = time.time()
        client_host = request.client.host if request.client else "unknown"
        logger.info(
            f"Request started: {request.method} {request.url.path} "
            f"[{request_id}] from {client_host}"
        )

        # Process request
        try:
            response = await call_next(request)

            # Log response
            duration = time.time() - start_time
            logger.info(
                f"Request completed: {request.method} {request.url.path} "
                f"[{request_id}] - Status: {response.status_code} - "
                f"Duration: {duration:.3f}s"
            )

            # Add request ID to response headers
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            duration = time.time() - start_time
            logger.error(
                f"Request failed: {request.method} {request.url.path} "
                f"[{request_id}] - Error: {e!s} - Duration: {duration:.3f}s"
            )
            raise


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """Middleware for authentication using Basic Auth."""

    # Paths that don't require authentication
    EXEMPT_PATHS = ["/health", "/ready", "/metrics", "/docs", "/openapi.json"]

    @staticmethod
    def parse_basic_auth(authorization: str | None) -> tuple[str, str] | None:
        """Parse Basic Auth header.

        Args:
            authorization: Authorization header value

        Returns:
            Tuple of (username, password) or None if invalid
        """
        if not authorization:
            return None

        try:
            if not authorization.startswith("Basic "):
                return None

            encoded_credentials = authorization[6:]
            decoded_bytes = base64.b64decode(encoded_credentials)
            decoded_str = decoded_bytes.decode("utf-8")

            if ":" not in decoded_str:
                return None

            username, password = decoded_str.split(":", 1)
            return username, password

        except Exception as e:
            logger.debug(f"Failed to parse Basic Auth: {e}")
            return None

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Authenticate request.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler or authentication error
        """
        if any(request.url.path.startswith(path) for path in self.EXEMPT_PATHS):
            return await call_next(request)

        authorization = request.headers.get("Authorization")
        credentials = self.parse_basic_auth(authorization)

        if not credentials:
            logger.warning(
                f"No valid credentials provided for {request.method} {request.url.path}"
            )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "error": "AuthenticationError",
                    "message": "Valid credentials required",
                    "request_id": getattr(request.state, "request_id", "unknown"),
                },
                headers={"WWW-Authenticate": "Basic realm='OpenTofu Backend'"},
            )

        username, password = credentials

        # Authenticate user using database
        try:
            async with db_provider.get_session() as session:
                auth_service = AuthService(session)
                user = await auth_service.authenticate_user(username, password)

                if not user:
                    logger.warning(
                        f"Authentication failed for user '{username}' "
                        f"on {request.method} {request.url.path}"
                    )
                    return JSONResponse(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        content={
                            "error": "AuthenticationError",
                            "message": "Invalid credentials",
                            "request_id": getattr(
                                request.state, "request_id", "unknown"
                            ),
                        },
                        headers={"WWW-Authenticate": "Basic realm='OpenTofu Backend'"},
                    )

                # Store user info in request state
                request.state.user = {
                    "id": str(user.id),
                    "username": user.username,
                    "role": user.role.value,
                }

                # Process request
                response = await call_next(request)
                return response

        except Exception as e:
            logger.error(f"Authentication error: {e}", exc_info=True)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "error": "InternalServerError",
                    "message": "Authentication service error",
                    "request_id": getattr(request.state, "request_id", "unknown"),
                },
            )


class PayloadSizeMiddleware(BaseHTTPMiddleware):
    """Middleware for validating payload size."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Validate payload size.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler or payload too large error
        """
        # Only check for POST/PUT requests
        if request.method not in ["POST", "PUT"]:
            return await call_next(request)

        # Get content length
        content_length = request.headers.get("content-length")
        if content_length:
            size_bytes = int(content_length)
            max_size_bytes = settings.max_state_size_mb * 1024 * 1024

            if size_bytes > max_size_bytes:
                size_mb = size_bytes / (1024 * 1024)
                logger.warning(
                    f"Payload too large: {size_mb:.2f}MB exceeds "
                    f"maximum {settings.max_state_size_mb}MB"
                )
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={
                        "error": "PayloadTooLargeError",
                        "message": (
                            f"Payload size {size_mb:.2f}MB exceeds "
                            f"maximum {settings.max_state_size_mb}MB"
                        ),
                        "request_id": getattr(request.state, "request_id", "unknown"),
                    },
                )

        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware for rate limiting."""

    def __init__(self, app: FastAPI, rate_limit_per_minute: int | None = None) -> None:
        """Initialize rate limit middleware.

        Args:
            app: FastAPI application
            rate_limit_per_minute: Rate limit per minute
        """
        super().__init__(app)
        self.rate_limit = rate_limit_per_minute or settings.rate_limit_per_minute
        self.request_counts: dict[str, list[float]] = {}

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Apply rate limiting.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler or rate limit error
        """
        # Skip rate limiting for health checks
        if request.url.path in ["/health", "/ready", "/metrics"]:
            return await call_next(request)

        # Get client identifier (IP address)
        client_id = request.client.host if request.client else "unknown"

        # Get current time
        current_time = time.time()

        # Initialize or clean up request history
        if client_id not in self.request_counts:
            self.request_counts[client_id] = []

        # Remove requests older than 1 minute
        self.request_counts[client_id] = [
            t for t in self.request_counts[client_id] if current_time - t < 60
        ]

        # Check rate limit
        if len(self.request_counts[client_id]) >= self.rate_limit:
            logger.warning(
                f"Rate limit exceeded for {client_id}: "
                f"{len(self.request_counts[client_id])} requests in last minute"
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "RateLimitError",
                    "message": "Rate limit exceeded. Please try again later.",
                    "request_id": getattr(request.state, "request_id", "unknown"),
                },
                headers={
                    "Retry-After": "60",
                    "X-RateLimit-Limit": str(self.rate_limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        # Add current request
        self.request_counts[client_id].append(current_time)

        # Process request
        response = await call_next(request)

        # Add rate limit headers
        remaining = self.rate_limit - len(self.request_counts[client_id])
        response.headers["X-RateLimit-Limit"] = str(self.rate_limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, remaining))

        return response


class AuditMiddleware(BaseHTTPMiddleware):
    """Middleware for audit logging."""

    # Paths to skip audit logging
    SKIP_AUDIT_PATHS = ["/health", "/ready", "/metrics", "/docs", "/openapi.json", "/"]

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Log audit trail for state operations.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler
        """
        # Skip audit for exempt paths
        if request.url.path in self.SKIP_AUDIT_PATHS:
            return await call_next(request)

        # Extract state_id from path
        path_parts = request.url.path.strip("/").split("/")
        if not path_parts or not path_parts[0]:
            return await call_next(request)

        state_id = path_parts[0]

        # Determine action from method and path
        action = self._determine_action(request.method, request.url.path)
        if not action:
            return await call_next(request)

        # Get user info BEFORE processing request (set by AuthenticationMiddleware)
        user_info = getattr(request.state, "user", None)
        user_id = None
        if user_info:
            user_id = user_info.get("username") or user_info.get("common_name")

        # Get client info
        client_ip = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        request_id = getattr(request.state, "request_id", None)

        # Process request
        response = await call_next(request)

        # Only audit successful state operations (2xx responses)
        if response.status_code < 200 or response.status_code >= 300:
            return response

        # Log to stdout
        logger.info(
            f"Audit: {action} {state_id} "
            f"by {user_id or 'anonymous'} "
            f"from {client_ip or 'unknown'} "
            f"[{request_id or 'unknown'}]"
        )

        try:
            from app.infrastructure import db_provider
            from app.repositories.audit_repository import AuditRepository

            async def save_audit() -> None:
                async with db_provider.get_session() as session:
                    audit_repo = AuditRepository(session)
                    await audit_repo.create_audit_log(
                        state_id=state_id,
                        action=action,
                        user_id=user_id or "anonymous",
                        ip_address=client_ip,
                        user_agent=user_agent,
                        request_id=request_id,
                        details={
                            "method": request.method,
                            "path": str(request.url.path),
                            "status_code": response.status_code,
                        },
                    )

            import asyncio

            asyncio.create_task(save_audit())

        except Exception as e:
            logger.error(f"Failed to save audit log: {e}", exc_info=True)

        return response

    def _determine_action(self, method: str, path: str) -> str | None:
        """Determine audit action from HTTP method and path.

        Args:
            method: HTTP method
            path: Request path

        Returns:
            Action string or None if not auditable
        """
        path_lower = path.lower()

        # Lock operations
        if "/lock" in path_lower and method == "LOCK":
            return "lock"
        if "/unlock" in path_lower and method == "UNLOCK":
            return "unlock"
        if "force-unlock" in path_lower:
            return "force-unlock"

        # Admin operations
        if "/admin/states" in path_lower:
            if "/versions" in path_lower:
                return "list-versions"
            if "/rollback" in path_lower:
                return "rollback"
            if "/backup" in path_lower:
                return "backup"
            if "/restore" in path_lower:
                return "restore"

        # State CRUD operations
        if method == "GET":
            return "read"
        elif method in ["POST", "PUT"]:
            return "update"
        elif method == "DELETE":
            return "delete"

        return None
