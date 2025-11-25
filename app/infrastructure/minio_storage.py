"""MinIO storage provider implementation."""

import asyncio
from collections.abc import Callable
from typing import Any

from minio import Minio
from minio.error import S3Error

from app.core.exceptions import StorageError
from app.core.logging import get_logger
from app.infrastructure.storage import AbstractStorageProvider

logger = get_logger(__name__)


class MinIOStorageProvider(AbstractStorageProvider):
    """MinIO storage provider with S3-compatible API.

    This provider implements storage operations using MinIO, an S3-compatible
    object storage system suitable for development and production use.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize MinIO storage provider.

        Args:
            config: Configuration dictionary with keys:
                - endpoint: MinIO server endpoint (e.g., 'localhost:9000')
                - access_key: Access key for authentication
                - secret_key: Secret key for authentication
                - bucket: Bucket name for storing objects
                - secure: Whether to use HTTPS (default: False)
                - region: Optional region name
        """
        super().__init__(config)
        self._client: Minio | None = None
        self._bucket = self.config["bucket"]
        self._max_retries = self.config.get("max_retries", 3)
        self._retry_delay = self.config.get("retry_delay", 1.0)

    def _validate_config(self) -> None:
        """Validate MinIO configuration.

        Raises:
            ValueError: If required configuration is missing
        """
        required_fields = ["endpoint", "access_key", "secret_key", "bucket"]
        missing = [field for field in required_fields if field not in self.config]
        if missing:
            msg = f"Missing required MinIO configuration: {', '.join(missing)}"
            raise ValueError(msg)

    @property
    def client(self) -> Minio:
        """Get or create MinIO client.

        Returns:
            Configured MinIO client
        """
        if self._client is None:
            self._client = Minio(
                endpoint=self.config["endpoint"],
                access_key=self.config["access_key"],
                secret_key=self.config["secret_key"],
                secure=self.config.get("secure", False),
                region=self.config.get("region"),
            )
            logger.info(f"MinIO client created for endpoint: {self.config['endpoint']}")
        return self._client

    async def _ensure_bucket_exists(self) -> None:
        """Ensure the bucket exists, create if it doesn't."""
        try:
            loop = asyncio.get_event_loop()
            exists = await loop.run_in_executor(
                None,
                self.client.bucket_exists,
                self._bucket,
            )
            if not exists:
                await loop.run_in_executor(
                    None,
                    self.client.make_bucket,
                    self._bucket,
                )
                logger.info(f"Created MinIO bucket: {self._bucket}")
        except S3Error as e:
            logger.error(f"Failed to ensure bucket exists: {e}")
            raise StorageError(f"Failed to ensure bucket exists: {e}") from e

    async def _retry_operation(
        self, operation: Callable, *args: Any, **kwargs: Any
    ) -> Any:
        """Retry an operation with exponential backoff.

        Args:
            operation: Callable to retry
            *args: Positional arguments for operation
            **kwargs: Keyword arguments for operation

        Returns:
            Result of the operation

        Raises:
            StorageError: If all retries fail
        """
        last_error = None
        for attempt in range(self._max_retries):
            try:
                loop = asyncio.get_event_loop()
                return await loop.run_in_executor(None, operation, *args, **kwargs)
            except S3Error as e:
                last_error = e
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2**attempt)
                    logger.warning(
                        f"Operation failed (attempt {attempt + 1}/"
                        f"{self._max_retries}), retrying in {delay}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        f"Operation failed after {self._max_retries} attempts: {e}"
                    )

        raise StorageError(
            f"Operation failed after {self._max_retries} retries"
        ) from last_error

    async def store(self, key: str, content: bytes) -> str:
        """Store content in MinIO.

        Args:
            key: Object key
            content: Binary content to store

        Returns:
            Storage key where content was stored

        Raises:
            StorageError: If storage operation fails
        """
        await self._ensure_bucket_exists()

        try:
            from io import BytesIO

            data = BytesIO(content)
            await self._retry_operation(
                self.client.put_object,
                self._bucket,
                key,
                data,
                len(content),
            )
            logger.info(f"Stored object in MinIO: {key} ({len(content)} bytes)")
            return key
        except Exception as e:
            logger.error(f"Failed to store object in MinIO: {e}")
            raise StorageError(f"Failed to store object: {e}") from e

    async def retrieve(self, key: str) -> bytes:
        """Retrieve content from MinIO.

        Args:
            key: Object key

        Returns:
            Binary content

        Raises:
            StorageError: If retrieval fails or object not found
        """
        try:
            response = await self._retry_operation(
                self.client.get_object,
                self._bucket,
                key,
            )
            content = response.read()
            response.close()
            response.release_conn()
            logger.info(f"Retrieved object from MinIO: {key} ({len(content)} bytes)")
            return content
        except S3Error as e:
            if e.code == "NoSuchKey":
                logger.warning(f"Object not found in MinIO: {key}")
                raise StorageError(f"Object not found: {key}") from e
            logger.error(f"Failed to retrieve object from MinIO: {e}")
            raise StorageError(f"Failed to retrieve object: {e}") from e
        except Exception as e:
            logger.error(f"Failed to retrieve object from MinIO: {e}")
            raise StorageError(f"Failed to retrieve object: {e}") from e

    async def delete(self, key: str) -> None:
        """Delete content from MinIO.

        Args:
            key: Object key

        Raises:
            StorageError: If deletion fails
        """
        try:
            await self._retry_operation(
                self.client.remove_object,
                self._bucket,
                key,
            )
            logger.info(f"Deleted object from MinIO: {key}")
        except Exception as e:
            logger.error(f"Failed to delete object from MinIO: {e}")
            raise StorageError(f"Failed to delete object: {e}") from e

    async def list(self, prefix: str = "") -> list[str]:
        """List all objects with given prefix.

        Args:
            prefix: Optional prefix to filter objects

        Returns:
            List of object keys

        Raises:
            StorageError: If listing fails
        """
        try:
            loop = asyncio.get_event_loop()
            objects = await loop.run_in_executor(
                None,
                lambda: list(self.client.list_objects(self._bucket, prefix=prefix)),
            )
            keys = [obj.object_name for obj in objects]
            logger.info(f"Listed {len(keys)} objects from MinIO with prefix: {prefix}")
            return keys
        except Exception as e:
            logger.error(f"Failed to list objects from MinIO: {e}")
            raise StorageError(f"Failed to list objects: {e}") from e

    async def exists(self, key: str) -> bool:
        """Check if object exists in MinIO.

        Args:
            key: Object key

        Returns:
            True if object exists, False otherwise
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self.client.stat_object,
                self._bucket,
                key,
            )
            return True
        except S3Error as e:
            if e.code == "NoSuchKey":
                return False
            logger.error(f"Failed to check object existence in MinIO: {e}")
            raise StorageError(f"Failed to check object existence: {e}") from e
        except Exception as e:
            logger.error(f"Failed to check object existence in MinIO: {e}")
            raise StorageError(f"Failed to check object existence: {e}") from e

    async def health_check(self) -> bool:
        """Check MinIO storage health.

        Returns:
            True if MinIO is accessible, False otherwise
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self.client.bucket_exists,
                self._bucket,
            )
            logger.debug("MinIO health check passed")
            return True
        except Exception as e:
            logger.error(f"MinIO health check failed: {e}")
            return False
