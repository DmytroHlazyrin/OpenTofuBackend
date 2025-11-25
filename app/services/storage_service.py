"""Storage service with circuit breaker and retry logic."""

import asyncio
import logging
import time
from typing import Any

from app.core.exceptions import CircuitBreakerOpenError, StorageError
from app.infrastructure.storage import AbstractStorageProvider

logger = logging.getLogger(__name__)


class CircuitBreaker:
    """Circuit breaker for external service calls."""

    def __init__(
        self,
        failure_threshold: int = 5,
        timeout: int = 60,
        half_open_attempts: int = 1,
    ) -> None:
        """Initialize circuit breaker.

        Args:
            failure_threshold: Number of failures before opening circuit
            timeout: Seconds to wait before attempting half-open
            half_open_attempts: Number of successful attempts needed to close circuit
        """
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.half_open_attempts = half_open_attempts
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: float | None = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN

    async def call(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Execute function with circuit breaker protection.

        Args:
            func: Async function to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Function result

        Raises:
            CircuitBreakerOpenError: If circuit is open
        """
        if self.state == "OPEN":
            if (
                self.last_failure_time
                and time.time() - self.last_failure_time > self.timeout
            ):
                logger.info("Circuit breaker transitioning to HALF_OPEN")
                self.state = "HALF_OPEN"
                self.success_count = 0
            else:
                raise CircuitBreakerOpenError("storage")

        try:
            result = await func(*args, **kwargs)

            if self.state == "HALF_OPEN":
                self.success_count += 1
                if self.success_count >= self.half_open_attempts:
                    logger.info("Circuit breaker CLOSED after successful attempts")
                    self.state = "CLOSED"
                    self.failure_count = 0

            return result

        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.failure_count >= self.failure_threshold:
                logger.error(
                    f"Circuit breaker OPENED after {self.failure_count} failures"
                )
                self.state = "OPEN"

            raise e


class StorageService:
    """Service for managing state storage with reliability patterns."""

    def __init__(
        self,
        storage_provider: AbstractStorageProvider,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        """Initialize storage service.

        Args:
            storage_provider: Storage backend provider
            max_retries: Maximum number of retry attempts
            retry_delay: Initial delay between retries in seconds
            circuit_breaker: Optional circuit breaker instance
        """
        self.storage_provider = storage_provider
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.logger = logging.getLogger(__name__)

    async def _retry_with_backoff(
        self,
        func: Any,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute function with exponential backoff retry.

        Args:
            func: Async function to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Function result

        Raises:
            StorageError: If all retries fail
        """
        last_exception = None

        for attempt in range(self.max_retries):
            try:
                return await self.circuit_breaker.call(func, *args, **kwargs)
            except CircuitBreakerOpenError:
                raise
            except Exception as e:
                last_exception = e
                if attempt < self.max_retries - 1:
                    delay = self.retry_delay * (2**attempt)
                    self.logger.warning(
                        f"Storage operation failed "
                        f"(attempt {attempt + 1}/{self.max_retries}), "
                        f"retrying in {delay}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    self.logger.error(
                        f"Storage operation failed after "
                        f"{self.max_retries} attempts: {e}"
                    )

        raise StorageError(
            f"Storage operation failed after "
            f"{self.max_retries} attempts: {last_exception}"
        )

    async def store_state(self, key: str, content: bytes) -> str:
        """Store state content in storage backend.

        Args:
            key: Unique identifier for the state
            content: Binary state content

        Returns:
            Storage key where content was stored

        Raises:
            StorageError: If storage operation fails
            CircuitBreakerOpenError: If circuit breaker is open
        """
        self.logger.info(f"Storing state with key: {key}")
        try:
            storage_key = await self._retry_with_backoff(
                self.storage_provider.store,
                key,
                content,
            )
            self.logger.info(f"Successfully stored state: {key}")
            return storage_key
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to store state {key}: {e}")
            raise StorageError(f"Failed to store state: {e}") from e

    async def retrieve_state(self, key: str) -> bytes:
        """Retrieve state content from storage backend.

        Args:
            key: Unique identifier for the state

        Returns:
            Binary state content

        Raises:
            StorageError: If retrieval fails or content not found
            CircuitBreakerOpenError: If circuit breaker is open
        """
        self.logger.info(f"Retrieving state with key: {key}")
        try:
            content = await self._retry_with_backoff(
                self.storage_provider.retrieve,
                key,
            )
            self.logger.info(f"Successfully retrieved state: {key}")
            return content
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to retrieve state {key}: {e}")
            raise StorageError(f"Failed to retrieve state: {e}") from e

    async def delete_state(self, key: str) -> None:
        """Delete state content from storage backend.

        Args:
            key: Unique identifier for the state

        Raises:
            StorageError: If deletion fails
            CircuitBreakerOpenError: If circuit breaker is open
        """
        self.logger.info(f"Deleting state with key: {key}")
        try:
            await self._retry_with_backoff(
                self.storage_provider.delete,
                key,
            )
            self.logger.info(f"Successfully deleted state: {key}")
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to delete state {key}: {e}")
            raise StorageError(f"Failed to delete state: {e}") from e

    async def list_states(self, prefix: str = "") -> list[str]:
        """List all state keys with given prefix.

        Args:
            prefix: Optional prefix to filter keys

        Returns:
            List of storage keys

        Raises:
            StorageError: If listing fails
            CircuitBreakerOpenError: If circuit breaker is open
        """
        self.logger.info(f"Listing states with prefix: {prefix}")
        try:
            keys = await self._retry_with_backoff(
                self.storage_provider.list,
                prefix,
            )
            self.logger.info(f"Found {len(keys)} states with prefix: {prefix}")
            return keys
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to list states with prefix {prefix}: {e}")
            raise StorageError(f"Failed to list states: {e}") from e

    async def state_exists(self, key: str) -> bool:
        """Check if state exists in storage.

        Args:
            key: Unique identifier for the state

        Returns:
            True if state exists, False otherwise

        Raises:
            StorageError: If check fails
        """
        try:
            exists = await self._retry_with_backoff(
                self.storage_provider.exists,
                key,
            )
            return exists
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to check if state exists {key}: {e}")
            raise StorageError(f"Failed to check state existence: {e}") from e

    async def health_check(self) -> bool:
        """Check storage backend health.

        Returns:
            True if storage is healthy, False otherwise
        """
        try:
            return await self.storage_provider.health_check()
        except Exception as e:
            self.logger.error(f"Storage health check failed: {e}")
            return False
