import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Optional, TypeVar, Union

from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

"""
Advanced Redis caching service with intelligent invalidation and optimization strategies.



This service provides comprehensive caching capabilities including:
- Intelligent cache key generation with namespacing
- Cache warming strategies
- Tag-based invalidation
- TTL optimization based on content type
- Cache hit rate optimization
- Memory-efficient caching patterns"""


# Generic type variable for cache values
T = TypeVar("T")


class CacheContentType(Enum):
    """Cache content types with different TTL strategies."""

    REALTIME = "realtime"  # 1 minute
    FREQUENTLY_ACCESS = "frequent"  # 5 minutes
    USER_SPECIFIC = "user"  # 30 minutes
    GENERAL = "general"  # 1 hour
    STATIC = "static"  # 24 hours
    CONFIGURATION = "config"  # 12 hours


@dataclass
class CacheConfig:
    """Configuration for cache entries."""

    ttl_seconds: int
    content_type: CacheContentType
    namespace: str
    tags: Optional[list[str]] = None
    warmup_priority: int = 0  # 0 = no warmup, higher = higher priority


class AdvancedCachingService:
    """Advanced caching service with intelligent optimization strategies."""

    def __init__(self, redis_service: RedisService) -> None:
        """Initialize advanced caching service.

        Args:
            redis_service: Redis service instance
        """
        self.redis = redis_service
        self.cache_stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "invalidations": 0,
            "warmups": 0,
        }

        # TTL mapping for different content types
        self.ttl_mapping = {
            CacheContentType.REALTIME: 60,  # 1 minute
            CacheContentType.FREQUENTLY_ACCESS: 300,  # 5 minutes
            CacheContentType.USER_SPECIFIC: 1800,  # 30 minutes
            CacheContentType.GENERAL: 3600,  # 1 hour
            CacheContentType.STATIC: 86400,  # 24 hours
            CacheContentType.CONFIGURATION: 43200,  # 12 hours
        }

        # Cache warming registry
        self._warmup_registry: dict[str, Callable] = {}

    def generate_cache_key(self, namespace: str, identifier: str, *args) -> str:
        """Generate intelligent cache key with proper namespacing.

        Args:
            namespace: Cache namespace (e.g., 'user', 'memory', 'llm')
            identifier: Primary identifier
            *args: Additional parameters for key uniqueness

        Returns:
            Formatted cache key
        """
        # Create base key
        key_parts = [namespace, str(identifier)]

        # Add additional parameters if provided
        if args:
            # Hash complex parameters to keep keys manageable
            param_string = "|".join(str(arg) for arg in args)
            param_hash = hashlib.md5(param_string.encode()).hexdigest()[:8]
            key_parts.append(param_hash)

        return ":".join(key_parts)

    def generate_content_cache_key(
        self, content_type: str, query: str, user_id: Optional[str] = None
    ) -> str:
        """Generate cache key for content-based caching.

        Args:
            content_type: Type of content (e.g., 'llm_response', 'search_result')
            query: Content query or identifier
            user_id: Union user ID for personalization

        Returns:
            Content-based cache key
        """
        # Normalize query for better cache hits
        normalized_query = query.lower().strip()

        # Create semantic hash for similar queries
        query_hash = hashlib.sha256(normalized_query.encode()).hexdigest()[:12]

        key_parts = [content_type, "semantic", query_hash]

        if user_id:
            key_parts.append(f"user_{user_id}")

        return ":".join(key_parts)

    async def get_with_stats(self, key: str) -> Union[T, None]:
        """Get value from cache with statistics tracking.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found
        """
        value = await self.redis.get(key)

        if value is not None:
            self.cache_stats["hits"] += 1
        else:
            self.cache_stats["misses"] += 1

        return value

    async def get_json_with_stats(self, key: str) -> dict[str, JSONValue]:
        """Get JSON value from cache with statistics tracking.

        Args:
            key: Cache key

        Returns:
            Parsed JSON value or None if not found
        """
        value = await self.get_with_stats(key)

        if value:
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                # Invalid JSON, treat as cache miss
                self.cache_stats["misses"] += 1
                return None

        return None

    async def set_with_config(
        self, key: str, value: Union[str, int, float, bool, list], config: CacheConfig
    ) -> bool:
        """Set value in cache with advanced configuration.

        Args:
            key: Cache key
            value: Value to cache
            config: Cache configuration

        Returns:
            True if successful, False otherwise
        """
        # Serialize value if needed
        if isinstance(value, (dict, list)):
            serialized_value = json.dumps(value)
        else:
            serialized_value = str(value)

        # Set main cache entry
        success = await self.redis.set(key, serialized_value, expire=config.ttl_seconds)

        if success:
            self.cache_stats["sets"] += 1

            # Set up tag-based invalidation
            if config.tags:
                await self._setup_tag_invalidation(key, config.tags)

            # Register for warmup if needed
            if config.warmup_priority > 0:
                await self._register_for_warmup(key, config)

        return success

    async def invalidate_by_tags(self, tags: list[str]) -> int:
        """Invalidate cache entries by tags.

        Args:
            tags: List of tags to invalidate

        Returns:
            Number of keys invalidated
        """
        invalidated_count = 0

        for tag in tags:
            # Get keys associated with this tag
            tag_key = f"tag:{tag}"
            keys_to_invalidate = await self.redis.smembers(tag_key)

            # Invalidate each key
            for key in keys_to_invalidate:
                if await self.redis.delete(key):
                    invalidated_count += 1

            # Clean up tag set
            await self.redis.delete(tag_key)

        self.cache_stats["invalidations"] += invalidated_count
        return invalidated_count

    async def invalidate_namespace(self, namespace: str) -> int:
        """Invalidate all keys in a namespace.

        Args:
            namespace: Namespace to invalidate

        Returns:
            Number of keys invalidated
        """
        pattern = f"{namespace}:*"
        cursor = 0
        invalidated_count = 0

        while True:
            cursor, keys = await self.redis.scan(cursor, match=pattern, count=100)

            if keys:
                deleted = await self._delete_keys_batch(keys)
                invalidated_count += deleted

            if cursor == 0:
                break

        self.cache_stats["invalidations"] += invalidated_count
        return invalidated_count

    async def warmup_cache(self, priority_threshold: int = 1) -> int:
        """Warm up cache based on priority.

        Args:
            priority_threshold: Minimum priority to warm up

        Returns:
            Number of cache entries warmed up
        """
        warmed_up_count = 0

        # Get warmup candidates
        warmup_pattern = "warmup:*"
        cursor = 0

        while True:
            cursor, warmup_keys = await self.redis.scan(
                cursor, match=warmup_pattern, count=50
            )

            for warmup_key in warmup_keys:
                # Extract original key and config
                cache_key = warmup_key.replace("warmup:", "")
                config_data = await self.redis.get(warmup_key)

                if config_data:
                    try:
                        config = json.loads(config_data)
                        cache_config = CacheConfig(**config)

                        if (
                            cache_config.warmup_priority >= priority_threshold
                            and cache_key in self._warmup_registry
                        ):
                            # Execute warmup function
                            warmup_func = self._warmup_registry[cache_key]
                            result = await warmup_func()

                            if result is not None:
                                await self.set_with_config(
                                    cache_key, result, cache_config
                                )
                                warmed_up_count += 1
                    except (json.JSONDecodeError, TypeError):
                        continue

            if cursor == 0:
                break

        self.cache_stats["warmups"] += warmed_up_count
        return warmed_up_count

    def register_warmup_function(self, key: str, warmup_func: Callable) -> None:
        """Register a warmup function for a cache key.

        Args:
            key: Cache key
            warmup_func: Function to call for warming up cache
        """
        self._warmup_registry[key] = warmup_func

    async def optimize_ttl_based_on_usage(self, key: str, access_count: int) -> int:
        """Optimize TTL based on usage patterns.

        Args:
            key: Cache key
            access_count: Number of times key has been accessed

        Returns:
            Optimized TTL in seconds
        """
        # Base TTL consideration
        current_ttl = await self.redis.ttl(key)

        # Optimize based on access patterns
        if access_count > 100:  # Very frequently accessed
            return max(current_ttl, 86400)  # At least 24 hours
        elif access_count > 50:  # Frequently accessed
            return max(current_ttl, 43200)  # At least 12 hours
        elif access_count > 10:  # Moderately accessed
            return max(current_ttl, 7200)  # At least 2 hours
        else:  # Rarely accessed
            return min(current_ttl, 1800)  # At most 30 minutes

    async def get_cache_efficiency_metrics(
        self,
    ) -> dict[str, Union[str, int, float, bool]]:
        """Get comprehensive cache efficiency metrics.

        Returns:
            Dictionary with cache metrics
        """
        total_requests = self.cache_stats["hits"] + self.cache_stats["misses"]
        hit_rate = (
            (self.cache_stats["hits"] / total_requests * 100)
            if total_requests > 0
            else 0
        )

        # Get Redis info
        redis_info = await self.redis.info() or {}

        return {
            "hit_rate_percent": round(hit_rate, 2),
            "total_requests": total_requests,
            "cache_hits": self.cache_stats["hits"],
            "cache_misses": self.cache_stats["misses"],
            "cache_sets": self.cache_stats["sets"],
            "invalidations": self.cache_stats["invalidations"],
            "warmups": self.cache_stats["warmups"],
            "redis_hit_rate": redis_info.get("keyspace_hits", 0)
            / max(
                1,
                redis_info.get("keyspace_hits", 0)
                + redis_info.get("keyspace_misses", 0),
            )
            * 100,
            "memory_usage_bytes": redis_info.get("used_memory", 0),
            "connected_clients": redis_info.get("connected_clients", 0),
        }

    async def _setup_tag_invalidation(self, key: str, tags: list[str]) -> None:
        """Set up tag-based invalidation for a key.

        Args:
            key: Cache key
            tags: List of tags
        """
        for tag in tags:
            tag_key = f"tag:{tag}"
            await self.redis.sadd(tag_key, key)
            # Set tag to expire after main key
            await self.redis.expire(tag_key, 86400)  # 24 hours

    async def _register_for_warmup(self, key: str, config: CacheConfig) -> None:
        """Register key for cache warmup.

        Args:
            key: Cache key
            config: Cache configuration
        """
        warmup_key = f"warmup:{key}"
        config_data = json.dumps(
            {
                "ttl_seconds": config.ttl_seconds,
                "content_type": config.content_type.value,
                "namespace": config.namespace,
                "tags": config.tags,
                "warmup_priority": config.warmup_priority,
            }
        )
        await self.redis.set(warmup_key, config_data, expire=3600)  # 1 hour

    async def _delete_keys_batch(self, keys: list[str]) -> int:
        """Delete multiple keys efficiently.

        Args:
            keys: List of keys to delete

        Returns:
            Number of keys deleted
        """
        deleted_count = 0
        for key in keys:
            if await self.redis.delete(key):
                deleted_count += 1
        return deleted_count

    def create_cache_config(
        self,
        content_type: CacheContentType,
        namespace: str,
        tags: Optional[list[str]] = None,
        custom_ttl: Optional[int] = None,
        warmup_priority: int = 0,
    ) -> CacheConfig:
        """Create cache configuration with sensible defaults.

        Args:
            content_type: Type of content being cached
            namespace: Cache namespace
            tags: Union tags for invalidation
            custom_ttl: Custom TTL override
            warmup_priority: Warmup priority (0 = no warmup)

        Returns:
            Cache configuration
        """
        ttl_seconds = (
            custom_ttl if custom_ttl is not None else self.ttl_mapping[content_type]
        )

        return CacheConfig(
            ttl_seconds=ttl_seconds,
            content_type=content_type,
            namespace=namespace,
            tags=tags or [],
            warmup_priority=warmup_priority,
        )


# Convenience functions for common caching patterns
async def cache_user_data(
    redis_service: RedisService,
    user_id: str,
    data_type: str,
    data: Union[str, int, float, bool, list],
    ttl_minutes: int = 30,
) -> Union[str, list, bool]:
    """Cache user-specific data with standard configuration.

    Args:
        redis_service: Redis service instance
        user_id: User ID
        data_type: Type of data (e.g., 'profile', 'preferences')
        data: Data to cache
        ttl_minutes: TTL in minutes

    Returns:
        True if successful
    """
    cache_service = AdvancedCachingService(redis_service)
    key = cache_service.generate_cache_key("user", user_id, data_type)
    config = cache_service.create_cache_config(
        CacheContentType.USER_SPECIFIC,
        "user",
        tags=[f"user_{user_id}"],
        custom_ttl=ttl_minutes * 60,
    )

    return await cache_service.set_with_config(key, data, config)


async def cache_llm_response(
    redis_service: RedisService,
    query: str,
    response: str,
    user_id: Optional[str] = None,
) -> Union[str, list, bool]:
    """Cache LLM response with semantic key generation.

    Args:
        redis_service: Redis service instance
        query: Original query
        response: LLM response
        user_id: Union user ID

    Returns:
        True if successful
    """
    cache_service = AdvancedCachingService(redis_service)
    key = cache_service.generate_content_cache_key("llm_response", query, user_id)
    config = cache_service.create_cache_config(
        CacheContentType.GENERAL,
        "llm",
        tags=["llm", "response"] + ([f"user_{user_id}"] if user_id else []),
    )

    return await cache_service.set_with_config(key, response, config)


async def cache_system_config(
    redis_service: RedisService, config_name: str, config_data: dict
) -> Union[str, list, bool]:
    """Cache system configuration data.

    Args:
        redis_service: Redis service instance
        config_name: Configuration name
        config_data: Configuration data

    Returns:
        True if successful
    """
    cache_service = AdvancedCachingService(redis_service)
    key = cache_service.generate_cache_key("config", config_name)
    config = cache_service.create_cache_config(
        CacheContentType.CONFIGURATION, "system", tags=["config", "system"]
    )

    return await cache_service.set_with_config(key, config_data, config)
