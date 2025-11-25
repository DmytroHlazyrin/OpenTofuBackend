"""Redis cache provider for metadata caching."""

import json
from typing import Any

from redis.asyncio import ConnectionPool, Redis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CacheProvider:
    """Redis cache provider with connection pooling.

    This provider manages caching of state metadata and other frequently
    accessed data to improve performance and reduce database load.
    """

    def __init__(self, redis_url: str | None = None) -> None:
        """Initialize cache provider.

        Args:
            redis_url: Redis connection URL. If None, uses settings.redis_url
        """
        self._redis_url = redis_url or settings.redis_url
        self._pool: ConnectionPool | None = None
        self._client: Redis | None = None
        self._default_ttl = 3600  # 1 hour default TTL

    @property
    def pool(self) -> ConnectionPool:
        """Get or create Redis connection pool.

        Returns:
            Redis connection pool
        """
        if self._pool is None:
            self._pool = ConnectionPool.from_url(
                self._redis_url,
                max_connections=settings.redis_max_connections,
                decode_responses=False,
            )
            logger.info("Redis connection pool created")
        return self._pool

    @property
    def client(self) -> Redis:
        """Get or create Redis client.

        Returns:
            Redis async client
        """
        if self._client is None:
            self._client = Redis(connection_pool=self.pool)
            logger.info("Redis client created")
        return self._client

    async def get(self, key: str) -> Any | None:
        """Get value from cache.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found
        """
        try:
            value = await self.client.get(key)
            if value is None:
                logger.debug(f"Cache miss: {key}")
                return None

            # Deserialize JSON
            result = json.loads(value)
            logger.debug(f"Cache hit: {key}")
            return result
        except Exception as e:
            logger.error(f"Failed to get from cache: {e}")
            return None

    async def set(
        self,
        key: str,
        value: Any,
        ttl: int | None = None,
    ) -> bool:
        """Set value in cache with TTL.

        Args:
            key: Cache key
            value: Value to cache (must be JSON serializable)
            ttl: Time to live in seconds. If None, uses default TTL

        Returns:
            True if successful, False otherwise
        """
        try:
            ttl = ttl or self._default_ttl
            serialized = json.dumps(value)
            await self.client.setex(key, ttl, serialized)
            logger.debug(f"Cached value: {key} (TTL: {ttl}s)")
            return True
        except Exception as e:
            logger.error(f"Failed to set cache: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete value from cache.

        Args:
            key: Cache key

        Returns:
            True if key was deleted, False otherwise
        """
        try:
            result = await self.client.delete(key)
            if result > 0:
                logger.debug(f"Deleted from cache: {key}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete from cache: {e}")
            return False

    async def exists(self, key: str) -> bool:
        """Check if key exists in cache.

        Args:
            key: Cache key

        Returns:
            True if key exists, False otherwise
        """
        try:
            result = await self.client.exists(key)
            return result > 0
        except Exception as e:
            logger.error(f"Failed to check cache existence: {e}")
            return False

    async def invalidate_pattern(self, pattern: str) -> int:
        """Invalidate all keys matching pattern.

        Args:
            pattern: Key pattern (e.g., 'state:*')

        Returns:
            Number of keys deleted
        """
        try:
            keys = []
            async for key in self.client.scan_iter(match=pattern):
                keys.append(key)

            if keys:
                deleted = await self.client.delete(*keys)
                logger.info(f"Invalidated {deleted} cache keys matching: {pattern}")
                return deleted
            return 0
        except Exception as e:
            logger.error(f"Failed to invalidate cache pattern: {e}")
            return 0

    async def get_state_metadata(self, state_id: str) -> dict[str, Any] | None:
        """Get cached state metadata.

        Args:
            state_id: State identifier

        Returns:
            State metadata dictionary or None if not cached
        """
        key = f"state:metadata:{state_id}"
        return await self.get(key)

    async def set_state_metadata(
        self,
        state_id: str,
        metadata: dict[str, Any],
        ttl: int | None = None,
    ) -> bool:
        """Cache state metadata.

        Args:
            state_id: State identifier
            metadata: Metadata dictionary to cache
            ttl: Time to live in seconds

        Returns:
            True if successful, False otherwise
        """
        key = f"state:metadata:{state_id}"
        return await self.set(key, metadata, ttl)

    async def invalidate_state(self, state_id: str) -> bool:
        """Invalidate all cached data for a state.

        Args:
            state_id: State identifier

        Returns:
            True if any keys were deleted, False otherwise
        """
        pattern = f"state:*:{state_id}"
        deleted = await self.invalidate_pattern(pattern)
        return deleted > 0

    async def health_check(self) -> bool:
        """Check Redis connection health.

        Returns:
            True if Redis is healthy, False otherwise
        """
        try:
            await self.client.ping()
            logger.debug("Redis health check passed")
            return True
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return False

    async def close(self) -> None:
        """Close Redis connections and cleanup resources."""
        if self._client is not None:
            await self._client.aclose()
            logger.info("Redis client closed")
            self._client = None

        if self._pool is not None:
            await self._pool.aclose()
            logger.info("Redis connection pool closed")
            self._pool = None


# Global cache provider instance
cache_provider = CacheProvider()
