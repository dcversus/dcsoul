import logging
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Optional, cast

from src.core.types.shared_types import JSONValue

"""
Rate limiting service using Redis with sliding window algorithm."""

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Redis-based rate limiter using sliding window algorithm.

    Features:
    - Sliding window rate limiting
    - Multiple rate limit rules per key
    - Distributed locks for atomic operations
    - Graceful degradation when Redis is unavailable
    - Metrics and monitoring
    """

    def __init__(self, redis_service: Optional[Any] = None) -> None:
        """Initialize rate limiter with Redis service."""
        self.redis_service = redis_service
        self.prefix = "rate_limit:"

        # Default rate limits (requests per window in seconds)
        self.default_limits = {
            "global": {"requests": 1000, "window": 60},  # 1000 req/min globally
            "user": {"requests": 100, "window": 60},  # 100 req/min per user
            "api": {"requests": 10, "window": 60},  # 10 req/min per API call
            "command": {"requests": 20, "window": 60},  # 20 req/min per command
        }

        # Fallback in-memory cache for when Redis is unavailable
        self.fallback_cache: dict[str, dict[str, Any]] = {}

    async def is_allowed(
        self,
        key: str,
        limit_type: str = "user",
        custom_limit: Optional[dict] = None,
        identifier: Optional[str] = None,
    ) -> dict[str, JSONValue]:
        """
        Check if request is allowed under rate limit.

        Args:
            key: Unique key for rate limiting (e.g., user_id, IP address)
            limit_type: Type of rate limit (global, user, api, command)
            custom_limit: Custom limit config {"requests": int, "window": int}
            identifier: Additional identifier for the key

        Returns:
            Dict with:
            - allowed:Union[str, List[Dict[str, str]],bool] - whether request is allowed
            - remaining: int - remaining requests
            - reset_time: int - time when limit resets
            - current_usage: int - current usage count
            - limit: int - rate limit threshold
        """
        try:
            # Use custom limit if provided, otherwise use default
            limit_config = custom_limit or self.default_limits.get(
                limit_type, self.default_limits["user"]
            )
            max_requests = limit_config["requests"]
            window_seconds = limit_config["window"]

            # Create full key
            full_key = f"{self.prefix}{limit_type}:{key}"
            if identifier:
                full_key += f":{identifier}"

            # Check if Redis is available
            if self.redis_service and await self.redis_service.is_healthy():
                return await self._check_redis_rate_limit(
                    full_key, max_requests, window_seconds
                )
            else:
                logger.warning("Redis unavailable, using fallback rate limiting")
                return await self._check_fallback_rate_limit(
                    full_key, max_requests, window_seconds
                )

        except Exception as e:
            logger.error(f"Rate limiting error: {e}")
            # Fail open - allow request if rate limiting fails
            return {
                "allowed": True,
                "remaining": 999999,
                "reset_time": int(time.time()) + 60,
                "current_usage": 0,
                "limit": max_requests if "max_requests" in locals() else 100,
                "error": str(e),
            }

    async def _check_redis_rate_limit(
        self, key: str, max_requests: int, window_seconds: int
    ) -> dict[str, JSONValue]:
        """Check rate limit using Redis sliding window."""
        redis = cast(
            "Any", self.redis_service
        )  # Cast to Any for mypy since we checked availability
        current_time = time.time()
        window_start = current_time - window_seconds

        # Use Redis list for sliding window
        list_key = f"{key}:timestamps"

        try:
            # Clean old entries
            await redis.ltrim(list_key, 0, -1000)  # Keep last 1000 for performance

            # Remove old timestamps
            while True:
                oldest_timestamp = await redis.lrange(list_key, -1, -1)
                if not oldest_timestamp:
                    break

                try:
                    oldest_time = float(oldest_timestamp[0])
                    if oldest_time < window_start:
                        await redis.rpop(list_key)
                    else:
                        break
                except (ValueError, IndexError):
                    await redis.rpop(list_key)
                    break

            # Get current count
            current_count = await redis.llen(list_key)

            # Check if allowed
            if current_count >= max_requests:
                # Get oldest timestamp for reset time
                oldest = await redis.lrange(list_key, -1, -1)
                reset_time = (
                    int(float(oldest[0])) + window_seconds
                    if oldest
                    else int(current_time + window_seconds)
                )

                return {
                    "allowed": False,
                    "remaining": 0,
                    "reset_time": reset_time,
                    "current_usage": current_count,
                    "limit": max_requests,
                }

            # Add current timestamp
            await redis.lpush(list_key, str(current_time))
            await redis.expire(list_key, window_seconds + 60)  # Extra buffer

            # Update count
            current_count = await redis.llen(list_key)

            return {
                "allowed": True,
                "remaining": max(0, max_requests - current_count),
                "reset_time": int(current_time + window_seconds),
                "current_usage": current_count,
                "limit": max_requests,
            }

        except Exception as e:
            logger.error(f"Redis rate limiting error: {e}")
            raise

    async def _check_fallback_rate_limit(
        self, key: str, max_requests: int, window_seconds: int
    ) -> dict[str, JSONValue]:
        """Fallback rate limiting using in-memory cache."""
        current_time = time.time()

        # Initialize or get cache entry
        if key not in self.fallback_cache:
            self.fallback_cache[key] = {
                "timestamps": [0.0],  # Initialize with float timestamp
                "window_start": current_time,
            }

        cache_entry = self.fallback_cache[key]

        # Clean old entries
        window_start = current_time - window_seconds
        timestamps_list = cast("list", cache_entry["timestamps"])
        cache_entry["timestamps"] = [
            float(ts)
            for ts in timestamps_list
            if isinstance(ts, (int, float)) and ts > window_start
        ]

        # Update window start if needed
        if (
            isinstance(cache_entry["window_start"], (int, float))
            and cache_entry["window_start"] < window_start
        ):
            cache_entry["window_start"] = window_start

        timestamps_list = cast("list", cache_entry["timestamps"])
        current_count = len(timestamps_list)

        # Check if allowed
        if current_count >= max_requests:
            reset_time = (
                float(timestamps_list[0]) + window_seconds
                if timestamps_list
                else int(current_time + window_seconds)
            )

            return {
                "allowed": False,
                "remaining": 0,
                "reset_time": int(reset_time),
                "current_usage": current_count,
                "limit": max_requests,
                "fallback": True,
            }

        # Add current timestamp
        timestamps_list = cast("list", cache_entry["timestamps"])
        timestamps_list.append(current_time)
        cache_entry["timestamps"] = timestamps_list

        # Cleanup old cache entries periodically
        if len(self.fallback_cache) > 1000:  # Limit cache size
            current_time_window = current_time - 3600  # 1 hour ago
            keys_to_remove = [
                k
                for k, v in self.fallback_cache.items()
                if isinstance(v, dict)
                and isinstance(v.get("window_start"), (int, float))
                and v["window_start"] < current_time_window
            ]
            for k in keys_to_remove:
                del self.fallback_cache[k]

        return {
            "allowed": True,
            "remaining": max(0, max_requests - len(timestamps_list)),
            "reset_time": int(current_time + window_seconds),
            "current_usage": len(timestamps_list),
            "limit": max_requests,
            "fallback": True,
        }

    async def get_usage_stats(
        self,
        key: Optional[str] = None,
        limit_type: str = "user",
        identifier: Optional[str] = None,
    ) -> dict[str, JSONValue]:
        """Get current usage statistics for a key."""
        try:
            full_key = f"{self.prefix}{limit_type}:{key}"
            if identifier:
                full_key += f":{identifier}"

            if self.redis_service and await self.redis_service.is_healthy():
                redis = cast("Any", self.redis_service)
                list_key = f"{full_key}:timestamps"
                current_count = await redis.llen(list_key)

                # Get timestamps for detailed analysis
                timestamps = await redis.lrange(list_key, 0, -1)
                if timestamps:
                    timestamps_float = [
                        float(ts) for ts in timestamps if ts.replace(".", "").isdigit()
                    ]
                    if timestamps_float:
                        oldest = min(timestamps_float)
                        newest = max(timestamps_float)
                        time_span = newest - oldest

                        return {
                            "current_usage": current_count,
                            "oldest_request": datetime.fromtimestamp(
                                oldest, tz=timezone.utc
                            ).isoformat(),
                            "newest_request": datetime.fromtimestamp(
                                newest, tz=timezone.utc
                            ).isoformat(),
                            "time_span_seconds": time_span,
                            "requests_per_second": current_count / max(time_span, 1),
                            "fallback": False,
                        }

                return {
                    "current_usage": current_count,
                    "fallback": False,
                }
            else:
                # Fallback stats
                if full_key in self.fallback_cache:
                    cache_entry = self.fallback_cache[full_key]
                    timestamps = cache_entry["timestamps"]

                    if timestamps:
                        oldest = min(timestamps)
                        newest = max(timestamps)
                        time_span = newest - oldest

                        return {
                            "current_usage": len(timestamps),
                            "oldest_request": datetime.fromtimestamp(
                                oldest, tz=timezone.utc
                            ).isoformat(),
                            "newest_request": datetime.fromtimestamp(
                                newest, tz=timezone.utc
                            ).isoformat(),
                            "time_span_seconds": time_span,
                            "requests_per_second": len(timestamps) / max(time_span, 1),
                            "fallback": True,
                        }

                return {
                    "current_usage": 0,
                    "fallback": True,
                }

        except Exception as e:
            logger.error(f"Failed to get usage stats: {e}")
            return {
                "current_usage": 0,
                "error": str(e),
            }

    async def reset_limit(
        self,
        key: Optional[str] = None,
        limit_type: str = "user",
        identifier: Optional[str] = None,
    ) -> bool:
        """Reset rate limit for a specific key."""
        try:
            full_key = f"{self.prefix}{limit_type}:{key}"
            if identifier:
                full_key += f":{identifier}"

            if self.redis_service and await self.redis_service.is_healthy():
                redis = cast("Any", self.redis_service)
                list_key = f"{full_key}:timestamps"
                result = await redis.delete(list_key)
                return bool(result)  # Convert to boolean

            # Reset fallback cache
            if full_key in self.fallback_cache:
                del self.fallback_cache[full_key]
                return True

            return False

        except Exception as e:
            logger.error(f"Failed to reset rate limit: {e}")
            return False

    async def cleanup_expired_entries(self) -> dict[str, JSONValue]:
        """Clean up expired rate limit entries."""
        try:
            if not self.redis_service or not await self.redis_service.is_healthy():
                # Clean fallback cache
                current_time = time.time()
                one_hour_ago = current_time - 3600

                keys_to_remove = [
                    k
                    for k, v in self.fallback_cache.items()
                    if v["window_start"] < one_hour_ago
                ]

                for k in keys_to_remove:
                    del self.fallback_cache[k]

                return {
                    "redis_cleanup": False,
                    "fallback_cleanup": True,
                    "entries_removed": len(keys_to_remove),
                }

            # Redis cleanup - scan for expired keys
            redis = cast("Any", self.redis_service)
            pattern = f"{self.prefix}*"
            cursor = 0
            keys_checked = 0
            keys_removed = 0

            while True:
                cursor, keys = await redis.scan(cursor, match=pattern, count=100)
                keys_checked += len(keys)

                for key in keys:
                    if key.endswith(":timestamps"):
                        # Check if the list is expired
                        ttl = await redis.ttl(key)
                        if ttl == -1:  # No expiration set
                            # Set default expiration
                            await redis.expire(key, 3600)  # 1 hour
                        elif ttl == -2:  # Key doesn't exist
                            keys_removed += 1

                if cursor == 0:
                    break

            return {
                "redis_cleanup": True,
                "keys_checked": keys_checked,
                "keys_removed": keys_removed,
                "fallback_cleanup": False,
            }

        except Exception as e:
            logger.error(f"Failed to cleanup expired entries: {e}")
            return {"error": str(e)}

    async def get_rate_limit_metrics(self) -> dict[str, JSONValue]:
        """Get overall rate limiting metrics."""
        try:
            redis_available = bool(
                self.redis_service and await self.redis_service.is_healthy()
            )
            metrics = {
                "redis_available": redis_available,
                "fallback_cache_size": len(self.fallback_cache),
                "configured_limits": self.default_limits,
                "timestamp": datetime.utcnow().isoformat(),
            }

            if metrics["redis_available"]:
                redis = cast("Any", self.redis_service)
                # Count rate limit keys in Redis
                pattern = f"{self.prefix}*"
                cursor = 0
                total_keys = 0
                active_keys = 0

                while True:
                    cursor, keys = await redis.scan(cursor, match=pattern, count=100)
                    total_keys += len(keys)

                    for key in keys:
                        if key.endswith(":timestamps"):
                            count = await redis.llen(key)
                            if count > 0:
                                active_keys += 1

                    if cursor == 0:
                        break

                metrics.update(
                    {
                        "redis_total_keys": total_keys,
                        "redis_active_keys": active_keys,
                    }
                )

            return cast("dict[str, JSONValue]", metrics)

        except Exception as e:
            logger.error(f"Failed to get rate limit metrics: {e}")
            return {"error": str(e)}


# Decorator for rate limiting
def rate_limit(
    key_func: Callable,
    limit_type: str = "user",
    custom_limit: Optional[dict] = None,
) -> Callable:
    """
    Decorator for rate limiting function calls.

    Args:
        key_func: Function that generates rate limit key from arguments
        limit_type: Type of rate limit to apply
        custom_limit: Custom rate limit configuration
    """

    def decorator(func: Callable) -> Callable:
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Get Redis service (assuming it's available via dependency injection)
            # This is a simplified version - in practice you'd use proper DI
            redis_service = kwargs.get("redis_service") or (
                args[0].redis_service
                if args and hasattr(args[0], "redis_service")
                else None
            )

            if not redis_service:
                logger.warning("No Redis service available for rate limiting")
                return await func(*args, **kwargs)

            rate_limiter = RateLimiter(redis_service)

            # Generate key
            try:
                key = key_func(*args, **kwargs)
            except Exception as e:
                logger.error(f"Failed to generate rate limit key: {e}")
                return await func(*args, **kwargs)

            # Check rate limit
            result = await rate_limiter.is_allowed(key, limit_type, custom_limit)

            if not result["allowed"]:
                raise RateLimitExceeded(
                    f"Rate limit exceeded for {key}. "
                    f"Limit: {result['limit']}, Current: {result['current_usage']}, "
                    f"Resets at: {result['reset_time']}"
                )

            # Call function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


class RateLimitExceeded(Exception):
    """Exception raised when rate limit is exceeded."""
