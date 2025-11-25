"""Infrastructure layer for external services."""

from app.core.config import settings
from app.infrastructure.cache import CacheProvider, cache_provider
from app.infrastructure.database import DatabaseProvider, db_provider
from app.infrastructure.minio_storage import MinIOStorageProvider
from app.infrastructure.s3_storage import S3StorageProvider
from app.infrastructure.storage import AbstractStorageProvider, create_storage_provider

# Singleton storage provider instance
_storage_provider: AbstractStorageProvider | None = None


def get_storage_provider() -> AbstractStorageProvider:
    """Get or create storage provider instance.

    Returns:
        Configured storage provider instance
    """
    global _storage_provider

    if _storage_provider is None:
        # Get storage config from settings
        storage_config = settings.storage_config or {}

        # Add default MinIO config if not provided
        if settings.storage_type == "minio" and not storage_config:
            storage_config = {
                "endpoint": settings.minio_endpoint,
                "access_key": settings.minio_access_key,
                "secret_key": settings.minio_secret_key,
                "bucket": settings.minio_bucket,
                "secure": settings.minio_secure,
            }

        # Add default S3 config if not provided
        if settings.storage_type == "s3" and not storage_config:
            storage_config = {
                "bucket": settings.s3_bucket,
                "region": settings.s3_region,
                "use_iam_role": settings.s3_use_iam_role,
            }
            if settings.s3_access_key_id:
                storage_config["access_key_id"] = settings.s3_access_key_id
            if settings.s3_secret_access_key:
                storage_config["secret_access_key"] = settings.s3_secret_access_key
            if settings.s3_endpoint_url:
                storage_config["endpoint_url"] = settings.s3_endpoint_url

        _storage_provider = create_storage_provider(
            settings.storage_type,
            storage_config,
        )

    return _storage_provider


# Initialize storage provider on module import
storage_provider = get_storage_provider()


__all__ = [
    "AbstractStorageProvider",
    "CacheProvider",
    "DatabaseProvider",
    "MinIOStorageProvider",
    "S3StorageProvider",
    "cache_provider",
    "create_storage_provider",
    "db_provider",
    "get_storage_provider",
    "storage_provider",
]
