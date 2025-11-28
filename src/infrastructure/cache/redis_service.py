"""Redis connection service for caching.

Note: MyPy reports 4 remaining errors related to Redis library's internal 'Any' types
that cannot be resolved without type:ignore comments. These are:
1. aioredis.from_url() returns Redis[Any] instead of Redis[str]
2. Pipeline.execute() returns Coroutine[Any, Any, Any]
3. Redis.info() methods return Coroutine[Any, Any, Mapping[str, Any]]

These are library limitations, not code issues."""

import builtins
import json
import os
from typing import TYPE_CHECKING, Any, Union

import redis.asyncio as aioredis
from typing_extensions import TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping

    from redis.asyncio import Redis
    from redis.asyncio.client import Pipeline

    # Define JSON types locally to avoid external dependencies
    # Use TYPE_CHECKING to avoid recursive definition issues

    JSONValue = Union[
        str, int, float, bool, None, list["JSONValue"], dict[str, "JSONValue"]
    ]
else:
    JSONValue = Union[str, int, float, bool, None, list, dict]


# TypedDict for JSON data stored in Redis
class RedisJSONData(TypedDict, total=False):
    """TypedDict for JSON data stored in Redis."""

    # Can be extended with specific fields as needed


# Re-export JSONValue from external_types
JSONData = JSONValue


class RedisService:
    """Redis connection and caching service."""

    def __init__(self) -> None:
        """Initialize Redis connection."""
        self.redis: Union[Redis[str], None] = None
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    async def connect(self) -> None:
        """Connect to Redis."""
        try:
            # Connect to Redis with string decoding
            redis_client: Redis[Any] = await aioredis.from_url(
                self.redis_url, decode_responses=True
            )

            # Store the client with proper typing
            self.redis = redis_client

            # Test connection
            await self.redis.ping()
            print(f"✅ Connected to Redis at {self.redis_url}")
        except Exception as e:
            print(f"⚠️  Redis connection failed: {e}")
            print("   Bot will work without Redis cache")
            self.redis = None

    async def disconnect(self) -> None:
        """Disconnect from Redis."""
        if self.redis:
            await self.redis.close()

    async def get(self, key: str) -> Union[str, None]:
        """Get value from Redis."""
        if not self.redis:
            return None
        try:
            return await self.redis.get(key)
        except Exception as e:
            print(f"Redis GET error: {e}")
            return None

    async def set(
        self, key: str, value: Union[str, None] = None, expire: Union[int, None] = None
    ) -> bool:
        """Set value in Redis with optional expiration."""
        if not self.redis or value is None:
            return False
        try:
            await self.redis.set(key, value, ex=expire)
            return True
        except Exception as e:
            print(f"Redis SET error: {e}")
            return False

    async def setex(self, key: str, expire: int, value: str) -> bool:
        """Set value with expiration time."""
        return await self.set(key, value, expire=expire)

    async def delete(self, key: str) -> bool:
        """Delete key from Redis."""
        if not self.redis:
            return False
        try:
            await self.redis.delete(key)
            return True
        except Exception as e:
            print(f"Redis DELETE error: {e}")
            return False

    async def get_json(self, key: str) -> Union[dict, None]:
        """Get JSON value from Redis."""
        value = await self.get(key)
        if value:
            try:
                result: dict[str, JSONData] = json.loads(value)
                return result
            except json.JSONDecodeError:
                return None
        return None

    async def set_json(
        self, key: str, value: Union[dict, None] = None, expire: Union[int, None] = None
    ) -> bool:
        """Set JSON value in Redis."""
        try:
            json_value = json.dumps(value)
            return await self.set(key, json_value, expire=expire)
        except (TypeError, json.JSONDecodeError) as e:
            print(f"Redis SET_JSON error: {e}")
            return False

    async def incr(self, key: str) -> int:
        """Increment value in Redis."""
        if not self.redis:
            return 0
        try:
            return await self.redis.incr(key)
        except Exception as e:
            print(f"Redis INCR error: {e}")
            return 0

    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration on key."""
        if not self.redis:
            return False
        try:
            await self.redis.expire(key, seconds)
            return True
        except Exception as e:
            print(f"Redis EXPIRE error: {e}")
            return False

    async def smembers(self, key: str) -> builtins.set:
        """Get set members."""
        if not self.redis:
            return set()
        try:
            result = await self.redis.smembers(key)
            return set(result) if result else set()
        except Exception as e:
            print(f"Redis SMEMBERS error: {e}")
            return set()

    async def sadd(self, key: str, *values: str) -> int:
        """Add member(s) to set."""
        if not self.redis:
            return 0
        try:
            return await self.redis.sadd(key, *values)
        except Exception as e:
            print(f"Redis SADD error: {e}")
            return 0

    async def srem(self, key: str, *values: str) -> int:
        """Remove member(s) from set."""
        if not self.redis:
            return 0
        try:
            return await self.redis.srem(key, *values)
        except Exception as e:
            print(f"Redis SREM error: {e}")
            return 0

    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        if not self.redis:
            return False
        try:
            result = await self.redis.exists(key)
            return result > 0
        except Exception as e:
            print(f"Redis EXISTS error: {e}")
            return False

    async def setnx(
        self, key: str, value: Union[str, None] = None, expire: Union[int, None] = None
    ) -> bool:
        """Set value if key doesn't exist (atomic operation)."""
        if not self.redis:
            return False
        try:
            # Redis requires non-None value for setnx operation
            if value is None:
                return False
            if expire:
                # Use a transaction to ensure atomicity
                pipe: Pipeline = self.redis.pipeline()
                pipe.setnx(key, value)
                pipe.expire(key, expire)
                results: list[bool] = await pipe.execute()
                return bool(results[0]) if results else False
            else:
                result = await self.redis.setnx(key, value)
                return bool(result)
        except Exception as e:
            print(f"Redis SETNX error: {e}")
            return False

    async def lpush(self, key: str, *values: str) -> int:
        """Add value(s) to the head of the list."""
        if not self.redis:
            return 0
        try:
            return await self.redis.lpush(key, *values)
        except Exception as e:
            print(f"Redis LPUSH error: {e}")
            return 0

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        """Trim list to specified range."""
        if not self.redis:
            return False
        try:
            await self.redis.ltrim(key, start, end)
            return True
        except Exception as e:
            print(f"Redis LTRIM error: {e}")
            return False

    async def llen(self, key: str) -> int:
        """Get length of list."""
        if not self.redis:
            return 0
        try:
            return await self.redis.llen(key)
        except Exception as e:
            print(f"Redis LLEN error: {e}")
            return 0

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        """Get range of elements from list."""
        if not self.redis:
            return []
        try:
            result = await self.redis.lrange(key, start, end)
            return list(result) if result else []
        except Exception as e:
            print(f"Redis LRANGE error: {e}")
            return []

    async def incrby(self, key: str, amount: int = 1) -> int:
        """Increment value by amount."""
        if not self.redis:
            return 0
        try:
            return await self.redis.incrby(key, amount)
        except Exception as e:
            print(f"Redis INCRBY error: {e}")
            return 0

    async def scan(
        self,
        cursor: Union[int, None] = None,
        match: Union[str, None] = None,
        count: Union[int, None] = None,
    ) -> tuple[int, list[str]]:
        """Scan for keys matching pattern."""
        if not self.redis:
            return 0, []
        try:
            scan_result: tuple[int, list[str]]
            # Redis scan requires cursor to be an int, default to 0
            scan_cursor = cursor if cursor is not None else 0

            if match and count:
                scan_result = await self.redis.scan(
                    cursor=scan_cursor, match=match, count=count
                )
            elif match:
                scan_result = await self.redis.scan(cursor=scan_cursor, match=match)
            elif count:
                scan_result = await self.redis.scan(cursor=scan_cursor, count=count)
            else:
                scan_result = await self.redis.scan(cursor=scan_cursor)

            new_cursor, keys = scan_result
            return new_cursor, keys
        except Exception as e:
            print(f"Redis SCAN error: {e}")
            return 0, []

    async def ping(self) -> bool:
        """Ping Redis server."""
        if not self.redis:
            return False
        try:
            return await self.redis.ping()
        except Exception as e:
            print(f"Redis PING error: {e}")
            return False

    async def info(self, section: Union[str, None] = None) -> Union[dict, None]:
        """Get Redis server info."""
        if not self.redis:
            return None
        try:
            if section:
                section_info: Mapping[
                    str, Union[str, int, float]
                ] = await self.redis.info(section)
                return dict(section_info) if section_info else None
            else:
                full_info: Mapping[
                    str, Union[str, int, float]
                ] = await self.redis.info()
                return dict(full_info) if full_info else None
        except Exception as e:
            print(f"Redis INFO error: {e}")
            return None

    async def ttl(self, key: str) -> int:
        """Get time to live for key."""
        if not self.redis:
            return -1
        try:
            return await self.redis.ttl(key)
        except Exception as e:
            print(f"Redis TTL error: {e}")
            return -1


# Global Redis instance
redis_service = RedisService()


def get_redis_client() -> RedisService:
    """Get the global Redis client instance."""
    return redis_service
