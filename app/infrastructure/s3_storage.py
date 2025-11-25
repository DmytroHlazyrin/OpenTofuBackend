"""AWS S3 storage provider implementation."""

import asyncio
from collections.abc import Callable
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.exceptions import StorageError
from app.core.logging import get_logger
from app.infrastructure.storage import AbstractStorageProvider

logger = get_logger(__name__)


class S3StorageProvider(AbstractStorageProvider):
    """AWS S3 storage provider.

    This provider implements storage operations using AWS S3 with support for
    IAM roles, credentials, and standard S3 features.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize S3 storage provider.

        Args:
            config: Configuration dictionary with keys:
                - bucket: S3 bucket name
                - region: AWS region (default: us-east-1)
                - access_key_id: Optional AWS access key ID
                - secret_access_key: Optional AWS secret access key
                - endpoint_url: Optional custom endpoint URL
                - use_iam_role: Whether to use IAM role (default: False)
        """
        super().__init__(config)
        self._client = None
        self._bucket = self.config["bucket"]
        self._max_retries = self.config.get("max_retries", 3)
        self._retry_delay = self.config.get("retry_delay", 1.0)

    def _validate_config(self) -> None:
        """Validate S3 configuration.

        Raises:
            ValueError: If required configuration is missing
        """
        if "bucket" not in self.config:
            msg = "Missing required S3 configuration: bucket"
            raise ValueError(msg)

        # If not using IAM role, require credentials
        if not self.config.get("use_iam_role", False):
            required_creds = ["access_key_id", "secret_access_key"]
            missing = [field for field in required_creds if field not in self.config]
            if missing:
                msg = (
                    f"Missing required S3 credentials: {', '.join(missing)}. "
                    "Set use_iam_role=true to use IAM role instead."
                )
                raise ValueError(msg)

    @property
    def client(self) -> Any:
        """Get or create S3 client.

        Returns:
            Configured boto3 S3 client
        """
        if self._client is None:
            session_kwargs = {}

            if not self.config.get("use_iam_role", False):
                session_kwargs["aws_access_key_id"] = self.config.get("access_key_id")
                session_kwargs["aws_secret_access_key"] = self.config.get(
                    "secret_access_key"
                )

            session = boto3.Session(**session_kwargs)

            client_kwargs = {
                "service_name": "s3",
                "region_name": self.config.get("region", "us-east-1"),
            }

            # Add custom endpoint if provided (for S3-compatible services)
            if "endpoint_url" in self.config:
                client_kwargs["endpoint_url"] = self.config["endpoint_url"]

            self._client = session.client(**client_kwargs)
            logger.info(
                f"S3 client created for bucket: {self._bucket} "
                f"in region: {self.config.get('region', 'us-east-1')}"
            )

        return self._client

    async def _ensure_bucket_exists(self) -> None:
        """Ensure the bucket exists, create if it doesn't."""
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.client.head_bucket(Bucket=self._bucket),
            )
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code == "404":
                try:
                    region = self.config.get("region", "us-east-1")
                    create_kwargs = {"Bucket": self._bucket}

                    # LocationConstraint not needed for us-east-1
                    if region != "us-east-1":
                        create_kwargs["CreateBucketConfiguration"] = {
                            "LocationConstraint": region
                        }

                    await loop.run_in_executor(
                        None,
                        lambda: self.client.create_bucket(**create_kwargs),
                    )
                    logger.info(f"Created S3 bucket: {self._bucket}")
                except ClientError as create_error:
                    logger.error(f"Failed to create bucket: {create_error}")
                    raise StorageError(
                        f"Failed to create bucket: {create_error}"
                    ) from create_error
            else:
                logger.error(f"Failed to check bucket existence: {e}")
                raise StorageError(f"Failed to check bucket existence: {e}") from e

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
            except (ClientError, BotoCoreError) as e:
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
        """Store content in S3.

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
            await self._retry_operation(
                lambda: self.client.put_object(
                    Bucket=self._bucket,
                    Key=key,
                    Body=content,
                ),
            )
            logger.info(f"Stored object in S3: {key} ({len(content)} bytes)")
            return key
        except Exception as e:
            logger.error(f"Failed to store object in S3: {e}")
            raise StorageError(f"Failed to store object: {e}") from e

    async def retrieve(self, key: str) -> bytes:
        """Retrieve content from S3.

        Args:
            key: Object key

        Returns:
            Binary content

        Raises:
            StorageError: If retrieval fails or object not found
        """
        try:
            response = await self._retry_operation(
                lambda: self.client.get_object(
                    Bucket=self._bucket,
                    Key=key,
                ),
            )
            content = response["Body"].read()
            logger.info(f"Retrieved object from S3: {key} ({len(content)} bytes)")
            return content
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code == "NoSuchKey":
                logger.warning(f"Object not found in S3: {key}")
                raise StorageError(f"Object not found: {key}") from e
            logger.error(f"Failed to retrieve object from S3: {e}")
            raise StorageError(f"Failed to retrieve object: {e}") from e
        except Exception as e:
            logger.error(f"Failed to retrieve object from S3: {e}")
            raise StorageError(f"Failed to retrieve object: {e}") from e

    async def delete(self, key: str) -> None:
        """Delete content from S3.

        Args:
            key: Object key

        Raises:
            StorageError: If deletion fails
        """
        try:
            await self._retry_operation(
                lambda: self.client.delete_object(
                    Bucket=self._bucket,
                    Key=key,
                ),
            )
            logger.info(f"Deleted object from S3: {key}")
        except Exception as e:
            logger.error(f"Failed to delete object from S3: {e}")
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
            response = await loop.run_in_executor(
                None,
                lambda: self.client.list_objects_v2(
                    Bucket=self._bucket,
                    Prefix=prefix,
                ),
            )

            keys = []
            if "Contents" in response:
                keys = [obj["Key"] for obj in response["Contents"]]

            logger.info(f"Listed {len(keys)} objects from S3 with prefix: {prefix}")
            return keys
        except Exception as e:
            logger.error(f"Failed to list objects from S3: {e}")
            raise StorageError(f"Failed to list objects: {e}") from e

    async def exists(self, key: str) -> bool:
        """Check if object exists in S3.

        Args:
            key: Object key

        Returns:
            True if object exists, False otherwise
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.client.head_object(
                    Bucket=self._bucket,
                    Key=key,
                ),
            )
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code == "404":
                return False
            logger.error(f"Failed to check object existence in S3: {e}")
            raise StorageError(f"Failed to check object existence: {e}") from e
        except Exception as e:
            logger.error(f"Failed to check object existence in S3: {e}")
            raise StorageError(f"Failed to check object existence: {e}") from e

    async def health_check(self) -> bool:
        """Check S3 storage health.

        Returns:
            True if S3 is accessible, False otherwise
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.client.head_bucket(Bucket=self._bucket),
            )
            logger.debug("S3 health check passed")
            return True
        except Exception as e:
            logger.error(f"S3 health check failed: {e}")
            return False
