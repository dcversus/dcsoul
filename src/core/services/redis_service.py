"""Redis connection service for caching."""

import json
import os
from typing import Any, Dict, List, Optional

import redis.asyncio as aioredis  # type: ignore[import-untyped]


class RedisService:
    """Redis connection and caching service."""

    def __init__(self):
        """Initialize Redis connection."""
        self.redis: Optional[aioredis.Redis] = None  # type: ignore[type-arg]
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    async def connect(self) -> None:
        """Connect to Redis."""
        try:
            self.redis = await aioredis.from_url(self.redis_url, decode_responses=True)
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

    async def get(self, key: str) -> Optional[Any]:
        """Get value from Redis."""
        if not self.redis:
            return None
        try:
            return await self.redis.get(key)
        except Exception as e:
            print(f"Redis GET error: {e}")
            return None

    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value in Redis with optional expiration."""
        if not self.redis:
            return False
        try:
            await self.redis.set(key, value, ex=expire)
            return True
        except Exception as e:
            print(f"Redis SET error: {e}")
            return False

    async def setex(self, key: str, expire: int, value: Any) -> bool:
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

    async def get_json(self, key: str) -> Optional[Any]:
        """Get JSON value from Redis."""
        value = await self.get(key)
        if value:
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return None

    async def set_json(
        self, key: str, value: Any, expire: Optional[int] = None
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

    async def smembers(self, key: str) -> set:
        """Get set members."""
        if not self.redis:
            return set()
        try:
            result = await self.redis.smembers(key)
            return set(result) if result else set()
        except Exception as e:
            print(f"Redis SMEMBERS error: {e}")
            return set()

    async def sadd(self, key: str, *values) -> int:
        """Add member(s) to set."""
        if not self.redis:
            return 0
        try:
            return await self.redis.sadd(key, *values)
        except Exception as e:
            print(f"Redis SADD error: {e}")
            return 0

    async def srem(self, key: str, *values) -> int:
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

    async def setnx(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value if key doesn't exist (atomic operation)."""
        if not self.redis:
            return False
        try:
            if expire:
                # Use a transaction to ensure atomicity
                pipe = self.redis.pipeline()
                pipe.setnx(key, value)
                pipe.expire(key, expire)
                results = await pipe.execute()
                return results[0]  # setnx result
            else:
                result = await self.redis.setnx(key, value)
                return result
        except Exception as e:
            print(f"Redis SETNX error: {e}")
            return False

    async def lpush(self, key: str, *values) -> int:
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

    async def lrange(self, key: str, start: int, end: int) -> List[Any]:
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
        self, cursor: int = 0, match: Optional[str] = None, count: Optional[int] = None
    ) -> tuple[int, List[str]]:
        """Scan for keys matching pattern."""
        if not self.redis:
            return 0, []
        try:
            if match and count:
                cursor, keys = await self.redis.scan(
                    cursor=cursor, match=match, count=count
                )
            elif match:
                cursor, keys = await self.redis.scan(cursor=cursor, match=match)
            elif count:
                cursor, keys = await self.redis.scan(cursor=cursor, count=count)
            else:
                cursor, keys = await self.redis.scan(cursor=cursor)
            return cursor, list(keys) if keys else []
        except Exception as e:
            print(f"Redis SCAN error: {e}")
            return 0, []

    async def ping(self) -> bool:
        """Ping Redis server."""
        if not self.redis:
            return False
        try:
            result = await self.redis.ping()
            return result
        except Exception as e:
            print(f"Redis PING error: {e}")
            return False

    async def info(self, section: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Get Redis server info."""
        if not self.redis:
            return None
        try:
            if section:
                result = await self.redis.info(section)
                return dict(result) if result else None
            else:
                result = await self.redis.info()
                return dict(result) if result else None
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


def get_redis_client():
    """Get the global Redis client instance."""
    return redis_service
