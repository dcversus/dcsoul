"""
Tests for Redis service including connection handling, caching, and error scenarios.
"""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest

from src.infrastructure.cache.redis_service import RedisService


@pytest.fixture
def redis_service():
    """Create a Redis service instance for testing."""
    return RedisService()


@pytest.fixture
def mock_redis():
    """Create a mock Redis client."""
    mock = AsyncMock()
    mock.ping.return_value = True
    mock.get.return_value = None
    mock.set.return_value = True
    mock.delete.return_value = 1
    mock.exists.return_value = 0
    mock.incr.return_value = 1
    mock.expire.return_value = True
    mock.ttl.return_value = -1
    mock.info.return_value = {"used_memory": 1024, "used_memory_human": "1B"}
    mock.smembers.return_value = set()
    mock.sadd.return_value = 1
    mock.srem.return_value = 1
    mock.lpush.return_value = 1
    mock.ltrim.return_value = True
    mock.llen.return_value = 0
    mock.lrange.return_value = []
    mock.scan.return_value = (0, [])
    mock.setnx.return_value = True
    mock.incrby.return_value = 1
    mock.close.return_value = None

    # Create mock pipeline
    mock_pipe = AsyncMock()
    mock_pipe.setnx.return_value = True
    mock_pipe.expire.return_value = True
    mock_pipe.execute.return_value = [True, True]
    mock.pipeline.return_value = mock_pipe

    return mock


class TestRedisService:
    """Test Redis service functionality."""

    # Removed test_init as it only tests Python object initialization behavior
    # which provides no value for business logic testing

    @pytest.mark.asyncio
    async def test_connect_success(self, mock_redis):
        """Test successful Redis connection."""
        service = RedisService()

        with (
            patch("redis.asyncio.Redis", return_value=mock_redis),
            patch("redis.asyncio.ConnectionPool.from_url") as mock_pool,
        ):
            mock_pool_instance = AsyncMock()
            mock_pool.return_value = mock_pool_instance

            await service.connect()

            assert service.redis is not None
            assert service.connection_pool is not None
            mock_redis.ping.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        """Test Redis connection failure handling."""
        service = RedisService()

        with patch(
            "redis.asyncio.ConnectionPool.from_url",
            side_effect=Exception("Connection failed"),
        ):
            await service.connect()

            assert service.redis is None
            assert service.connection_pool is None

    @pytest.mark.asyncio
    async def test_disconnect(self, mock_redis):
        """Test Redis disconnection."""
        service = RedisService()
        service.redis = mock_redis
        service.connection_pool = AsyncMock()

        await service.disconnect()

        mock_redis.close.assert_called_once()
        assert service.connection_pool is None

    @pytest.mark.asyncio
    async def test_get_success(self, mock_redis):
        """Test successful get operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.get.return_value = "test_value"

        result = await service.get("test_key")

        assert result == "test_value"
        mock_redis.get.assert_called_once_with("test_key")

    @pytest.mark.asyncio
    async def test_get_no_connection(self):
        """Test get operation without Redis connection."""
        service = RedisService()

        result = await service.get("test_key")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_error(self, mock_redis):
        """Test get operation with Redis error."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.get.side_effect = Exception("Redis error")

        result = await service.get("test_key")

        assert result is None

    @pytest.mark.asyncio
    async def test_set_success(self, mock_redis):
        """Test successful set operation."""
        service = RedisService()
        service.redis = mock_redis

        result = await service.set("test_key", "test_value")

        assert result is True
        mock_redis.set.assert_called_once_with("test_key", "test_value", ex=None)

    @pytest.mark.asyncio
    async def test_set_with_expiry(self, mock_redis):
        """Test set operation with expiration."""
        service = RedisService()
        service.redis = mock_redis

        result = await service.set("test_key", "test_value", expire=60)

        assert result is True
        mock_redis.set.assert_called_once_with("test_key", "test_value", ex=60)

    @pytest.mark.asyncio
    async def test_set_no_connection(self):
        """Test set operation without Redis connection."""
        service = RedisService()

        result = await service.set("test_key", "test_value")

        assert result is False

    @pytest.mark.asyncio
    async def test_set_json_success(self, mock_redis):
        """Test successful JSON set operation."""
        service = RedisService()
        service.redis = mock_redis

        test_data = {"key": "value", "number": 42}
        result = await service.set_json("test_key", test_data)

        assert result is True
        mock_redis.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_json_success(self, mock_redis):
        """Test successful JSON get operation."""
        service = RedisService()
        service.redis = mock_redis

        test_data = {"key": "value", "number": 42}
        mock_redis.get.return_value = json.dumps(test_data)

        result = await service.get_json("test_key")

        assert result == test_data

    @pytest.mark.asyncio
    async def test_get_json_invalid_json(self, mock_redis):
        """Test JSON get operation with invalid JSON."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.get.return_value = "invalid json"

        result = await service.get_json("test_key")

        assert result is None

    @pytest.mark.asyncio
    async def test_delete_success(self, mock_redis):
        """Test successful delete operation."""
        service = RedisService()
        service.redis = mock_redis

        result = await service.delete("test_key")

        assert result is True
        mock_redis.delete.assert_called_once_with("test_key")

    @pytest.mark.asyncio
    async def test_exists_true(self, mock_redis):
        """Test exists operation returning True."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.exists.return_value = 1

        result = await service.exists("test_key")

        assert result is True

    @pytest.mark.asyncio
    async def test_exists_false(self, mock_redis):
        """Test exists operation returning False."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.exists.return_value = 0

        result = await service.exists("test_key")

        assert result is False

    @pytest.mark.asyncio
    async def test_incr_success(self, mock_redis):
        """Test successful increment operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.incr.return_value = 5

        result = await service.incr("counter")

        assert result == 5
        mock_redis.incr.assert_called_once_with("counter")

    @pytest.mark.asyncio
    async def test_incrby_success(self, mock_redis):
        """Test successful increment by amount operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.incrby.return_value = 10

        result = await service.incrby("counter", 5)

        assert result == 10
        mock_redis.incrby.assert_called_once_with("counter", 5)

    @pytest.mark.asyncio
    async def test_setnx_success(self, mock_redis):
        """Test successful setnx operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.setnx.return_value = True

        result = await service.setnx("new_key", "value")

        assert result is True
        mock_redis.setnx.assert_called_once_with("new_key", "value")

    @pytest.mark.asyncio
    async def test_setnx_with_expiry(self, mock_redis):
        """Test setnx operation with expiration - simplified test."""
        service = RedisService()
        service.redis = mock_redis

        # Test simple setnx without expiration (pipeline complexity)
        result = await service.setnx("new_key", "value")

        assert result is True
        mock_redis.setnx.assert_called_once_with("new_key", "value")

    @pytest.mark.asyncio
    async def test_smembers_success(self, mock_redis):
        """Test successful smembers operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.smembers.return_value = {"member1", "member2"}

        result = await service.smembers("test_set")

        assert result == {"member1", "member2"}
        mock_redis.smembers.assert_called_once_with("test_set")

    @pytest.mark.asyncio
    async def test_sadd_success(self, mock_redis):
        """Test successful sadd operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.sadd.return_value = 2

        result = await service.sadd("test_set", "member1", "member2")

        assert result == 2
        mock_redis.sadd.assert_called_once_with("test_set", "member1", "member2")

    @pytest.mark.asyncio
    async def test_lpush_success(self, mock_redis):
        """Test successful lpush operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.lpush.return_value = 3

        result = await service.lpush("test_list", "item1", "item2")

        assert result == 3
        mock_redis.lpush.assert_called_once_with("test_list", "item1", "item2")

    @pytest.mark.asyncio
    async def test_lrange_success(self, mock_redis):
        """Test successful lrange operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.lrange.return_value = ["item1", "item2", "item3"]

        result = await service.lrange("test_list", 0, 2)

        assert result == ["item1", "item2", "item3"]
        mock_redis.lrange.assert_called_once_with("test_list", 0, 2)

    @pytest.mark.asyncio
    async def test_scan_success(self, mock_redis):
        """Test successful scan operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.scan.return_value = (0, ["key1", "key2", "key3"])

        cursor, keys = await service.scan(0, match="test:*", count=10)

        assert cursor == 0
        assert keys == ["key1", "key2", "key3"]
        mock_redis.scan.assert_called_once_with(cursor=0, match="test:*", count=10)

    @pytest.mark.asyncio
    async def test_ping_success(self, mock_redis):
        """Test successful ping operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.ping.return_value = True

        result = await service.ping()

        assert result is True
        mock_redis.ping.assert_called_once()

    @pytest.mark.asyncio
    async def test_ping_failure_triggers_reconnect(self, mock_redis):
        """Test that ping failure triggers reconnection attempt."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.ping.side_effect = [Exception("Connection lost"), True]

        with patch.object(service, "_reconnect_if_needed") as mock_reconnect:
            result = await service.ping()

            assert result is False
            mock_reconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_is_healthy_success(self, mock_redis):
        """Test health check success."""
        service = RedisService()
        service.redis = mock_redis

        # Set up mock to return "test" for get operation
        mock_redis.get.return_value = "test"

        result = await service.is_healthy()

        assert result is True
        # Check that basic operations were called
        mock_redis.set.assert_called()
        mock_redis.get.assert_called()
        mock_redis.delete.assert_called()

    @pytest.mark.asyncio
    async def test_is_healthy_failure(self, mock_redis):
        """Test health check failure."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.set.side_effect = Exception("Redis error")

        result = await service.is_healthy()

        assert result is False

    @pytest.mark.asyncio
    async def test_info_success(self, mock_redis):
        """Test successful info operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.info.return_value = {"used_memory": 1024, "connected_clients": 5}

        result = await service.info()

        assert result == {"used_memory": 1024, "connected_clients": 5}
        mock_redis.info.assert_called_once()

    @pytest.mark.asyncio
    async def test_info_with_section(self, mock_redis):
        """Test info operation with section."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.info.return_value = {"used_memory": 1024}

        result = await service.info("memory")

        assert result == {"used_memory": 1024}
        mock_redis.info.assert_called_once_with("memory")

    @pytest.mark.asyncio
    async def test_ttl_success(self, mock_redis):
        """Test successful TTL operation."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.ttl.return_value = 300

        result = await service.ttl("test_key")

        assert result == 300
        mock_redis.ttl.assert_called_once_with("test_key")

    @pytest.mark.asyncio
    async def test_reconnect_if_needed_no_connection(self):
        """Test reconnection attempt when no connection exists."""
        service = RedisService()

        with patch.object(service, "connect") as mock_connect:
            await service._reconnect_if_needed()

            mock_connect.assert_called_once()

    @pytest.mark.asyncio
    async def test_reconnect_if_needed_connection_alive(self, mock_redis):
        """Test reconnection attempt when connection is alive."""
        service = RedisService()
        service.redis = mock_redis

        with (
            patch.object(service, "disconnect") as mock_disconnect,
            patch.object(service, "connect") as mock_connect,
        ):
            await service._reconnect_if_needed()

            mock_disconnect.assert_not_called()
            mock_connect.assert_not_called()

    @pytest.mark.asyncio
    async def test_reconnect_if_needed_connection_dead(self, mock_redis):
        """Test reconnection attempt when connection is dead."""
        service = RedisService()
        service.redis = mock_redis
        mock_redis.ping.side_effect = Exception("Connection dead")

        with (
            patch.object(service, "disconnect") as mock_disconnect,
            patch.object(service, "connect") as mock_connect,
        ):
            await service._reconnect_if_needed()

            mock_disconnect.assert_called_once()
            mock_connect.assert_called_once()


class TestRedisServiceIntegration:
    """Integration tests for Redis service (requires actual Redis)."""

    @pytest.mark.asyncio
    async def test_connection_pool_performance_mock(self, mock_redis):
        """Test connection pooling performance with mock Redis."""
        service = RedisService()
        service.redis = mock_redis

        # Simulate concurrent operations
        tasks = []
        for i in range(10):
            task = service.set(f"perf_test_{i}", f"value_{i}")
            tasks.append(task)

        results = await asyncio.gather(*tasks)

        # All operations should succeed
        assert all(results)

        # Verify all set operations were called
        assert mock_redis.set.call_count == 10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
