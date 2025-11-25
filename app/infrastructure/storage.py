"""Abstract storage provider interface and implementations."""

from abc import ABC, abstractmethod
from typing import Any


class StorageConfig(ABC):
    """Base configuration for storage providers."""

    @abstractmethod
    def validate(self) -> None:
        """Validate storage configuration.

        Raises:
            ValueError: If configuration is invalid
        """
        pass


class AbstractStorageProvider(ABC):
    """Abstract base class for storage providers.

    This interface defines the contract that all storage providers must implement
    to support different cloud storage backends (S3, MinIO, etc.).
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize storage provider with configuration.

        Args:
            config: Storage provider configuration dictionary
        """
        self.config = config
        self._validate_config()

    @abstractmethod
    def _validate_config(self) -> None:
        """Validate provider-specific configuration.

        Raises:
            ValueError: If configuration is invalid or missing required fields
        """
        pass

    @abstractmethod
    async def store(self, key: str, content: bytes) -> str:
        """Store content in storage backend.

        Args:
            key: Unique identifier for the content
            content: Binary content to store

        Returns:
            Storage key or URL where content was stored

        Raises:
            StorageError: If storage operation fails
        """
        pass

    @abstractmethod
    async def retrieve(self, key: str) -> bytes:
        """Retrieve content from storage backend.

        Args:
            key: Unique identifier for the content

        Returns:
            Binary content retrieved from storage

        Raises:
            StorageError: If content not found or retrieval fails
        """
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete content from storage backend.

        Args:
            key: Unique identifier for the content

        Raises:
            StorageError: If deletion fails
        """
        pass

    @abstractmethod
    async def list(self, prefix: str = "") -> list[str]:
        """List all keys with given prefix.

        Args:
            prefix: Optional prefix to filter keys

        Returns:
            List of storage keys matching the prefix

        Raises:
            StorageError: If listing fails
        """
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if content exists in storage.

        Args:
            key: Unique identifier for the content

        Returns:
            True if content exists, False otherwise
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check storage backend health.

        Returns:
            True if storage is healthy and accessible, False otherwise
        """
        pass


def create_storage_provider(
    storage_type: str,
    config: dict[str, Any],
) -> AbstractStorageProvider:
    """Factory function to create storage provider based on type.

    Args:
        storage_type: Type of storage provider ('minio' or 's3')
        config: Configuration dictionary for the provider

    Returns:
        Configured storage provider instance

    Raises:
        ValueError: If storage_type is not supported

    Example:
        >>> config = {
        ...     "endpoint": "localhost:9000",
        ...     "access_key": "minioadmin",
        ...     "secret_key": "minioadmin",
        ...     "bucket": "terraform-states"
        ... }
        >>> provider = create_storage_provider("minio", config)
    """
    # Import here to avoid circular dependencies
    from app.infrastructure.minio_storage import MinIOStorageProvider
    from app.infrastructure.s3_storage import S3StorageProvider

    providers = {
        "minio": MinIOStorageProvider,
        "s3": S3StorageProvider,
    }

    provider_class = providers.get(storage_type.lower())
    if provider_class is None:
        supported = ", ".join(providers.keys())
        msg = f"Unsupported storage type: {storage_type}. Supported types: {supported}"
        raise ValueError(msg)

    return provider_class(config)
