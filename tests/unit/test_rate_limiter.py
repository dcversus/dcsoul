"""
Tests for Redis-based rate limiting service.
"""

import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from src.core.services.rate_limiter import RateLimiter, RateLimitExceeded, rate_limit
from src.infrastructure.cache.redis_service import RedisService


@pytest.fixture
def mock_redis_service():
    """Create a mock Redis service."""
    mock = AsyncMock(spec=RedisService)
    mock.is_healthy.return_value = True
    mock.llen.return_value = 0
    mock.lpush.return_value = 1
    mock.ltrim.return_value = True
    mock.lrange.return_value = []
    mock.rpop.return_value = 1
    mock.expire.return_value = True
    mock.delete.return_value = 1
    mock.scan.return_value = (0, [])
    mock.ttl.return_value = 3600
    return mock


@pytest.fixture
def rate_limiter(mock_redis_service):
    """Create a RateLimiter instance with mock Redis."""
    return RateLimiter(mock_redis_service)


class TestRateLimiter:
    """Test rate limiter functionality."""

    @pytest.mark.asyncio
    async def test_init(self, mock_redis_service):
        """Test rate limiter initialization."""
        limiter = RateLimiter(mock_redis_service)

        assert limiter.redis_service == mock_redis_service
        assert limiter.prefix == "rate_limit:"
        assert "global" in limiter.default_limits
        assert "user" in limiter.default_limits
        assert limiter.fallback_cache == {}

    @pytest.mark.asyncio
    async def test_is_allowed_first_request(self, rate_limiter, mock_redis_service):
        """Test that first request is always allowed."""
        # Setup mock to return 0 for first call, then 1 after lpush
        mock_redis_service.llen.side_effect = [0, 1]
        mock_redis_service.lrange.return_value = []

        result = await rate_limiter.is_allowed("user123", "user")

        assert result["allowed"] is True
        assert result["remaining"] > 0
        assert result["current_usage"] == 1
        assert result["limit"] == 100  # Default user limit

        # Verify Redis calls
        mock_redis_service.ltrim.assert_called_once()
        mock_redis_service.lpush.assert_called_once()
        mock_redis_service.expire.assert_called_once()

    @pytest.mark.asyncio
    async def test_is_allowed_under_limit(self, rate_limiter, mock_redis_service):
        """Test request when under rate limit."""
        # Setup mock to return 5 for first call, then 6 after lpush
        mock_redis_service.llen.side_effect = [5, 6]
        mock_redis_service.lrange.return_value = []

        result = await rate_limiter.is_allowed("user123", "user")

        assert result["allowed"] is True
        assert result["current_usage"] == 6
        assert result["remaining"] == 94  # 100 - 6

    @pytest.mark.asyncio
    async def test_is_allowed_over_limit(self, rate_limiter, mock_redis_service):
        """Test request when over rate limit."""
        mock_redis_service.llen.return_value = 100  # At limit
        mock_redis_service.lrange.return_value = [
            str(time.time() - 30)
        ]  # 30 seconds ago

        result = await rate_limiter.is_allowed("user123", "user")

        assert result["allowed"] is False
        assert result["remaining"] == 0
        assert result["current_usage"] == 100

    @pytest.mark.asyncio
    async def test_is_allowed_with_custom_limit(self, rate_limiter, mock_redis_service):
        """Test rate limiting with custom limits."""
        custom_limit = {"requests": 10, "window": 30}
        mock_redis_service.llen.return_value = 5
        mock_redis_service.lrange.return_value = []

        result = await rate_limiter.is_allowed("api_key", "api", custom_limit)

        assert result["allowed"] is True
        assert result["limit"] == 10
        assert result["remaining"] == 5

    @pytest.mark.asyncio
    async def test_is_allowed_with_identifier(self, rate_limiter, mock_redis_service):
        """Test rate limiting with additional identifier."""
        mock_redis_service.llen.return_value = 0
        mock_redis_service.lrange.return_value = []

        result = await rate_limiter.is_allowed("user123", "command", identifier="help")

        assert result["allowed"] is True
        # Verify key includes identifier
        expected_key_part = "rate_limit:command:user123:help"
        mock_redis_service.lpush.assert_called()
        call_args = mock_redis_service.lpush.call_args[0]
        assert expected_key_part in call_args[0]

    @pytest.mark.asyncio
    async def test_is_allowed_redis_unavailable(self, rate_limiter, mock_redis_service):
        """Test rate limiting when Redis is unavailable."""
        mock_redis_service.is_healthy.return_value = False

        result = await rate_limiter.is_allowed("user123", "user")

        assert result["allowed"] is True
        assert result["fallback"] is True
        assert "rate_limit:user:user123" in rate_limiter.fallback_cache

    @pytest.mark.asyncio
    async def test_is_allowed_fallback_mode(self, rate_limiter, mock_redis_service):
        """Test rate limiting in fallback mode."""
        mock_redis_service.is_healthy.return_value = False

        # Make multiple requests to test fallback limiting
        for i in range(5):
            result = await rate_limiter.is_allowed("user123", "user")
            assert result["allowed"] is True
            assert result["fallback"] is True
            assert result["current_usage"] == i + 1

        # Check that cache entry was created
        assert "rate_limit:user:user123" in rate_limiter.fallback_cache
        cache_entry = rate_limiter.fallback_cache["rate_limit:user:user123"]
        assert len(cache_entry["timestamps"]) == 5

    @pytest.mark.asyncio
    async def test_is_allowed_fallback_over_limit(
        self, rate_limiter, mock_redis_service
    ):
        """Test rate limiting in fallback mode when over limit."""
        mock_redis_service.is_healthy.return_value = False

        # Set a very small limit for testing
        custom_limit = {"requests": 2, "window": 60}

        # Make requests up to limit
        for _i in range(2):
            result = await rate_limiter.is_allowed("user123", "user", custom_limit)
            assert result["allowed"] is True

        # Next request should be blocked
        result = await rate_limiter.is_allowed("user123", "user", custom_limit)
        assert result["allowed"] is False
        assert result["current_usage"] == 2
        assert result["remaining"] == 0

    @pytest.mark.asyncio
    async def test_is_allowed_error_handling(self, rate_limiter, mock_redis_service):
        """Test error handling in rate limiting."""
        mock_redis_service.is_healthy.side_effect = Exception("Redis error")

        result = await rate_limiter.is_allowed("user123", "user")

        # Should fail open - allow request on error
        assert result["allowed"] is True
        assert "error" in result

    @pytest.mark.asyncio
    async def test_get_usage_stats_redis_available(
        self, rate_limiter, mock_redis_service
    ):
        """Test getting usage stats when Redis is available."""
        current_time = time.time()
        timestamps = [str(current_time - 10), str(current_time - 5), str(current_time)]

        mock_redis_service.llen.return_value = 3
        mock_redis_service.lrange.return_value = timestamps

        result = await rate_limiter.get_usage_stats("user123", "user")

        assert result["current_usage"] == 3
        assert result["fallback"] is False
        assert "oldest_request" in result
        assert "newest_request" in result
        assert "time_span_seconds" in result
        assert "requests_per_second" in result

    @pytest.mark.asyncio
    async def test_get_usage_stats_fallback_mode(
        self, rate_limiter, mock_redis_service
    ):
        """Test getting usage stats in fallback mode."""
        mock_redis_service.is_healthy.return_value = False

        # Add some data to fallback cache
        current_time = time.time()
        rate_limiter.fallback_cache["rate_limit:user:user123"] = {
            "timestamps": [current_time - 10, current_time - 5, current_time],
            "window_start": current_time - 60,
        }

        result = await rate_limiter.get_usage_stats("user123", "user")

        assert result["current_usage"] == 3
        assert result["fallback"] is True
        assert "oldest_request" in result
        assert "newest_request" in result

    @pytest.mark.asyncio
    async def test_reset_limit_redis_available(self, rate_limiter, mock_redis_service):
        """Test resetting rate limit when Redis is available."""
        mock_redis_service.delete.return_value = 1

        result = await rate_limiter.reset_limit("user123", "user")

        assert result is True
        mock_redis_service.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_reset_limit_fallback_mode(self, rate_limiter, mock_redis_service):
        """Test resetting rate limit in fallback mode."""
        mock_redis_service.is_healthy.return_value = False

        # Add data to fallback cache
        rate_limiter.fallback_cache["rate_limit:user:user123"] = {
            "timestamps": [time.time()],
            "window_start": time.time() - 60,
        }

        result = await rate_limiter.reset_limit("user123", "user")

        assert result is True
        assert "rate_limit:user:user123" not in rate_limiter.fallback_cache

    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_redis_available(
        self, rate_limiter, mock_redis_service
    ):
        """Test cleanup when Redis is available."""
        mock_redis_service.scan.return_value = (
            0,
            ["rate_limit:user:user123:timestamps"],
        )
        mock_redis_service.ttl.return_value = -1  # No expiration set

        result = await rate_limiter.cleanup_expired_entries()

        assert result["redis_cleanup"] is True
        assert result["fallback_cleanup"] is False
        assert result["keys_checked"] == 1
        mock_redis_service.expire.assert_called_once()

    @pytest.mark.asyncio
    async def test_cleanup_expired_entries_fallback_mode(
        self, rate_limiter, mock_redis_service
    ):
        """Test cleanup in fallback mode."""
        mock_redis_service.is_healthy.return_value = False

        # Add old entries to fallback cache
        old_time = time.time() - 7200  # 2 hours ago
        rate_limiter.fallback_cache["rate_limit:user:old_user"] = {
            "timestamps": [old_time],
            "window_start": old_time,
        }
        rate_limiter.fallback_cache["rate_limit:user:recent_user"] = {
            "timestamps": [time.time()],
            "window_start": time.time() - 300,  # 5 minutes ago
        }

        result = await rate_limiter.cleanup_expired_entries()

        assert result["redis_cleanup"] is False
        assert result["fallback_cleanup"] is True
        assert result["entries_removed"] == 1
        assert "rate_limit:user:old_user" not in rate_limiter.fallback_cache
        assert "rate_limit:user:recent_user" in rate_limiter.fallback_cache

    @pytest.mark.asyncio
    async def test_get_rate_limit_metrics_redis_available(
        self, rate_limiter, mock_redis_service
    ):
        """Test getting rate limit metrics when Redis is available."""
        mock_redis_service.scan.return_value = (
            0,
            ["rate_limit:user:user123:timestamps"],
        )
        mock_redis_service.llen.return_value = 5

        result = await rate_limiter.get_rate_limit_metrics()

        assert result["redis_available"] is True
        assert result["redis_total_keys"] == 1
        assert result["redis_active_keys"] == 1
        assert "configured_limits" in result
        assert "timestamp" in result

    @pytest.mark.asyncio
    async def test_get_rate_limit_metrics_fallback_mode(
        self, rate_limiter, mock_redis_service
    ):
        """Test getting rate limit metrics in fallback mode."""
        mock_redis_service.is_healthy.return_value = False

        # Add some entries to fallback cache
        rate_limiter.fallback_cache["rate_limit:user:user1"] = {
            "timestamps": [time.time()],
            "window_start": time.time(),
        }
        rate_limiter.fallback_cache["rate_limit:user:user2"] = {
            "timestamps": [time.time()],
            "window_start": time.time(),
        }

        result = await rate_limiter.get_rate_limit_metrics()

        assert result["redis_available"] is False
        assert result["fallback_cache_size"] == 2
        assert "configured_limits" in result

    @pytest.mark.asyncio
    async def test_sliding_window_cleanup(self, rate_limiter, mock_redis_service):
        """Test that old entries are cleaned up in sliding window."""
        current_time = time.time()
        window_start = current_time - 60  # 1 minute window

        # Simulate old entries
        old_timestamps = [
            str(window_start - 10),
            str(window_start - 5),
        ]  # Outside window
        recent_timestamps = [
            str(window_start + 10),
            str(window_start + 20),
        ]  # Inside window

        # Mock lrange to return old timestamps first, then recent ones
        mock_redis_service.lrange.side_effect = [
            [old_timestamps[0]],  # First call returns oldest
            [recent_timestamps[0], recent_timestamps[1]],  # After cleanup
            [],  # No more old entries
        ]

        mock_redis_service.llen.return_value = 4  # Total count before cleanup
        mock_redis_service.rpop.return_value = 1  # Successful removal

        result = await rate_limiter.is_allowed("user123", "user")

        assert result["allowed"] is True
        # Verify cleanup was attempted
        assert mock_redis_service.rpop.call_count >= 1


class TestRateLimitDecorator:
    """Test rate limiting decorator."""

    @pytest.mark.asyncio
    async def test_rate_limit_decorator_success(self, mock_redis_service):
        """Test decorator when rate limit is not exceeded."""
        mock_redis_service.llen.return_value = 0
        mock_redis_service.lrange.return_value = []

        @rate_limit(key_func=lambda args, _: args[0], limit_type="user")
        async def test_function(user_id, redis_service=None):
            return f"Hello {user_id}"

        result = await test_function("user123", redis_service=mock_redis_service)

        assert result == "Hello user123"

    @pytest.mark.asyncio
    async def test_rate_limit_decorator_exceeded(self, mock_redis_service):
        """Test decorator when rate limit is exceeded."""
        mock_redis_service.llen.return_value = 100  # At limit
        mock_redis_service.lrange.return_value = [str(time.time())]

        @rate_limit(key_func=lambda user_id, _: user_id, limit_type="user")
        async def test_function(user_id, redis_service=None):
            return f"Hello {user_id}"

        with pytest.raises(RateLimitExceeded) as exc_info:
            await test_function("user123", redis_service=mock_redis_service)

        assert "Rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_rate_limit_decorator_no_redis(self):
        """Test decorator when Redis service is not available."""

        @rate_limit(key_func=lambda args, _: args[0], limit_type="user")
        async def test_function(user_id):
            return f"Hello {user_id}"

        # Should call function without rate limiting
        result = await test_function("user123")

        assert result == "Hello user123"

    @pytest.mark.asyncio
    async def test_rate_limit_decorator_key_func_error(self, mock_redis_service):
        """Test decorator when key function raises error."""

        @rate_limit(key_func=lambda _, __: 1 / 0, limit_type="user")  # This will raise
        async def test_function(user_id, redis_service=None):
            return f"Hello {user_id}"

        # Should call function without rate limiting on key generation error
        result = await test_function("user123", redis_service=mock_redis_service)

        assert result == "Hello user123"


class TestRateLimiterIntegration:
    """Integration tests for rate limiter (requires actual Redis)."""

    @pytest.mark.asyncio
    async def test_real_redis_rate_limiting(self):
        """Test rate limiting with real Redis instance."""
        redis_service = RedisService()
        redis_service.redis_url = "redis://localhost:6379/2"  # Use test DB

        try:
            await redis_service.connect()

            if not redis_service.redis:
                pytest.skip("Redis not available")

            limiter = RateLimiter(redis_service)
            custom_limit = {"requests": 3, "window": 5}  # 3 requests per 5 seconds

            # Make requests up to limit
            for i in range(3):
                result = await limiter.is_allowed("test_user", "user", custom_limit)
                assert result["allowed"] is True
                assert result["current_usage"] == i + 1
                assert result["remaining"] == 2 - i

            # Next request should be blocked
            result = await limiter.is_allowed("test_user", "user", custom_limit)
            assert result["allowed"] is False
            assert result["current_usage"] == 3
            assert result["remaining"] == 0

            # Wait for window to reset and try again
            await asyncio.sleep(6)  # Wait for window to expire

            result = await limiter.is_allowed("test_user", "user", custom_limit)
            assert result["allowed"] is True
            assert result["current_usage"] == 1

            # Cleanup
            await limiter.reset_limit("test_user", "user")
            await redis_service.disconnect()

        except Exception as e:
            if redis_service.redis:
                await redis_service.disconnect()
            raise e

    @pytest.mark.asyncio
    async def test_concurrent_requests(self):
        """Test rate limiting with concurrent requests."""
        import asyncio

        redis_service = RedisService()
        redis_service.redis_url = "redis://localhost:6379/2"

        try:
            await redis_service.connect()

            if not redis_service.redis:
                pytest.skip("Redis not available")

            limiter = RateLimiter(redis_service)
            custom_limit = {"requests": 5, "window": 10}

            # Make concurrent requests
            async def make_request(i):
                result = await limiter.is_allowed(
                    f"concurrent_user_{i}", "user", custom_limit
                )
                return result["allowed"]

            tasks = [make_request(i) for i in range(5)]
            results = await asyncio.gather(*tasks)

            # All should be allowed
            assert all(results)

            # Cleanup
            for i in range(5):
                await limiter.reset_limit(f"concurrent_user_{i}", "user")
            await redis_service.disconnect()

        except Exception as e:
            if redis_service.redis:
                await redis_service.disconnect()
            raise e


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
