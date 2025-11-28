"""
Integration Test Configuration and Fixtures

This file provides shared configuration and fixtures for all integration tests.
It includes database setup, service mocking, and environment configuration.
"""

import asyncio
import os
from datetime import datetime, timezone
from typing import Optional

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Test configuration
INTEGRATION_TEST_CONFIG = {
    "database": {
        "url": "sqlite+aiosqlite:///:memory:",
        "echo": False,
        "pool_size": 20,
        "max_overflow": 30,
    },
    "redis": {
        "host": "localhost",
        "port": 6379,
        "db": 1,  # Use test database
        "decode_responses": True,
    },
    "external_services": {
        "openai": {"model": "gpt-3.5-turbo", "max_tokens": 1000, "timeout": 30},
        "discord": {"timeout": 10},
    },
    "performance": {
        "max_concurrent_requests": 100,
        "timeout_seconds": 30,
        "retry_attempts": 3,
        "retry_delay": 0.1,
    },
}


@pytest_asyncio.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def integration_test_config():
    """Provide integration test configuration."""
    return INTEGRATION_TEST_CONFIG


@pytest_asyncio.fixture(scope="session")
async def test_database_engine():
    """Create test database engine for integration testing."""
    config = INTEGRATION_TEST_CONFIG["database"]

    engine = create_async_engine(
        config["url"],
        echo=config["echo"],
        future=True,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False, "timeout": 20},
        pool_size=config["pool_size"],
        max_overflow=config["max_overflow"],
    )

    # Create all tables
    from src.core.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture
async def test_database_session(test_database_engine):
    """Create test database session for each test."""
    async_session = async_sessionmaker(
        test_database_engine, class_=AsyncSession, expire_on_commit=False
    )

    session = async_session()
    yield session

    await session.close()


@pytest_asyncio.fixture
async def mock_redis_client():
    """Create mock Redis client for testing."""
    from unittest.mock import AsyncMock

    from redis.asyncio import Redis as AsyncRedis

    redis_mock = AsyncMock(spec=AsyncRedis)

    # Configure default mock responses
    redis_mock.ping.return_value = True
    redis_mock.get.return_value = None
    redis_mock.set.return_value = True
    redis_mock.setex.return_value = True
    redis_mock.delete.return_value = 1
    redis_mock.exists.return_value = 0
    redis_mock.expire.return_value = True
    redis_mock.hget.return_value = None
    redis_mock.hset.return_value = 1
    redis_mock.hgetall.return_value = {}
    redis_mock.keys.return_value = []
    redis_mock.flushdb.return_value = True

    return redis_mock


@pytest_asyncio.fixture
async def mock_openai_client():
    """Create mock OpenAI client for testing."""
    from unittest.mock import AsyncMock

    openai_mock = AsyncMock()

    # Configure default chat completion response
    openai_mock.chat.completions.create.return_value = {
        "choices": [
            {
                "message": {
                    "content": "This is a mock OpenAI response for integration testing."
                }
            }
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150},
        "model": "gpt-3.5-turbo",
    }

    # Configure default embedding response
    openai_mock.embeddings.create.return_value = {
        "data": [
            {
                "embedding": [0.1] * 1536  # Standard OpenAI embedding dimension
            }
        ],
        "model": "text-embedding-ada-002",
        "usage": {"prompt_tokens": 10, "total_tokens": 10},
    }

    return openai_mock


@pytest_asyncio.fixture
async def test_user(test_database_session):
    """Create test user for integration testing."""
    from src.core.models.user import User

    user = User(
        id=12345,
        username="integration_test_user",
        email="integration@test.com",
        is_premium=True,
        is_admin=False,
        created_at=datetime.now(timezone.utc),
    )

    test_database_session.add(user)
    await test_database_session.commit()
    await test_database_session.refresh(user)

    return user


@pytest_asyncio.fixture
async def test_admin(test_database_session):
    """Create test admin for integration testing."""
    from src.core.models.user import User

    admin = User(
        id=54321,
        username="integration_test_admin",
        email="admin@test.com",
        is_premium=True,
        is_admin=True,
        created_at=datetime.now(timezone.utc),
    )

    test_database_session.add(admin)
    await test_database_session.commit()
    await test_database_session.refresh(admin)

    return admin


@pytest_asyncio.fixture
async def test_friend(test_database_session, test_user):
    """Create test friend for integration testing."""
    from src.core.models.friend import Friend

    friend = Friend(
        id=67890,
        username="integration_test_friend",
        platform="telegram",
        platform_id="123456789",
        user_id=test_user.id,
        metadata={"source": "integration_test"},
        created_at=datetime.now(timezone.utc),
    )

    test_database_session.add(friend)
    await test_database_session.commit()
    await test_database_session.refresh(friend)

    return friend


@pytest_asyncio.fixture
async def sample_memories(test_database_session, test_friend):
    """Create sample memories for testing."""
    from src.core.models.memory import Category, Memory

    memories_data = [
        {
            "friend_id": test_friend.id,
            "content": "User loves hiking and mountain adventures",
            "category": Category.INTEREST,
            "embedding": [0.1, 0.2, 0.3] * 128,  # 384 dimensions
        },
        {
            "friend_id": test_friend.id,
            "content": "User is a software engineer at a tech company",
            "category": Category.WORK,
            "embedding": [0.2, 0.3, 0.4] * 128,
        },
        {
            "friend_id": test_friend.id,
            "content": "User enjoys photography in their free time",
            "category": Category.HOBBY,
            "embedding": [0.3, 0.4, 0.5] * 128,
        },
    ]

    created_memories = []

    for memory_data in memories_data:
        memory = Memory(
            friend_id=memory_data["friend_id"],
            content=memory_data["content"],
            category=memory_data["category"],
            embedding=memory_data["embedding"],
            created_at=datetime.now(timezone.utc),
        )

        test_database_session.add(memory)
        created_memories.append(memory)

    await test_database_session.commit()

    for memory in created_memories:
        await test_database_session.refresh(memory)

    return created_memories


@pytest_asyncio.fixture
async def test_event(test_database_session, test_user):
    """Create test event for integration testing."""
    from src.core.models.event import Event

    event = Event(
        title="Integration Test Event",
        description="This is a test event for integration testing purposes",
        start_time=datetime.now(timezone.utc),
        end_time=datetime.now(timezone.utc).replace(hour=lambda x: x + 2),
        location="Test Location",
        created_by=test_user.id,
        metadata={"test": True},
        created_at=datetime.now(timezone.utc),
    )

    test_database_session.add(event)
    await test_database_session.commit()
    await test_database_session.refresh(event)

    return event


class IntegrationTestHelper:
    """Helper class for integration testing utilities."""

    @staticmethod
    async def create_test_api_key(test_database_session, test_admin):
        """Create a test API key for authentication testing."""
        import secrets

        from src.core.models.api_key import APIKey

        api_key = APIKey(
            name="Integration Test Key",
            key=f"sk_test_{secrets.token_hex(16)}",
            permissions=["read", "write", "admin"],
            is_active=True,
            created_by=test_admin.id,
            created_at=datetime.now(timezone.utc),
        )

        test_database_session.add(api_key)
        await test_database_session.commit()
        await test_database_session.refresh(api_key)

        return api_key

    @staticmethod
    async def setup_mock_services(mock_redis_client, mock_openai_client):
        """Setup mock services with patches."""
        import patches

        # Patch Redis
        redis_patches = [
            patches.patch(
                "src.core.services.redis_service.AsyncRedis",
                return_value=mock_redis_client,
            ),
            patches.patch(
                "src.core.services.notification_engine.redis_client", mock_redis_client
            ),
        ]

        # Patch OpenAI
        openai_patches = [
            patches.patch(
                "src.core.services.llm_service.openai.AsyncOpenAI",
                return_value=mock_openai_client,
            )
        ]

        return {"redis_patches": redis_patches, "openai_patches": openai_patches}

    @staticmethod
    def create_test_http_responses():
        """Create common HTTP response mocks for testing."""
        from unittest.mock import AsyncMock

        success_response = AsyncMock()
        success_response.status = 200
        success_response.json.return_value = {"status": "success", "data": "test_data"}
        success_response.text.return_value = (
            '{"status": "success", "data": "test_data"}'
        )
        success_response.headers = {"Content-Type": "application/json"}

        error_response = AsyncMock()
        error_response.status = 500
        error_response.json.return_value = {"error": "Internal server error"}
        error_response.text.return_value = '{"error": "Internal server error"}'

        timeout_response = AsyncMock()
        timeout_response.status = 408
        timeout_response.json.return_value = {"error": "Request timeout"}

        return {
            "success": success_response,
            "error": error_response,
            "timeout": timeout_response,
        }


@pytest_asyncio.fixture
async def integration_helper():
    """Provide integration test helper utilities."""
    return IntegrationTestHelper()


# Integration test markers
def pytest_configure(config):
    """Configure pytest markers for integration tests."""
    config.addinivalue_line("markers", "integration: marks tests as integration tests")
    config.addinivalue_line("markers", "performance: marks tests as performance tests")
    config.addinivalue_line("markers", "e2e: marks tests as end-to-end tests")
    config.addinivalue_line(
        "markers", "error_recovery: marks tests as error recovery tests"
    )


# Environment setup for integration tests
@pytest.fixture(scope="session", autouse=True)
def setup_integration_test_environment():
    """Setup environment variables and configuration for integration tests."""
    # Set test environment variables
    os.environ["TESTING"] = "true"
    os.environ["INTEGRATION_TESTS"] = "true"

    # Use test database
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

    # Mock external services
    os.environ["MOCK_REDIS"] = "true"
    os.environ["MOCK_OPENAI"] = "true"

    # Configure logging for tests
    import logging

    logging.getLogger().setLevel(logging.WARNING)  # Reduce noise during tests

    yield

    # Cleanup after tests
    os.environ.pop("TESTING", None)
    os.environ.pop("INTEGRATION_TESTS", None)


# Performance monitoring utilities
class PerformanceMonitor:
    """Monitor and record performance metrics during tests."""

    def __init__(self):
        self.metrics = {}
        self.start_times = {}

    def start_timer(self, name: str):
        """Start timing a named operation."""
        import time

        self.start_times[name] = time.time()

    def end_timer(self, name: str) -> float:
        """End timing and return duration."""
        import time

        if name in self.start_times:
            duration = time.time() - self.start_times[name]
            self.metrics[name] = duration
            del self.start_times[name]
            return duration
        return 0.0

    def get_metrics(self) -> dict[str, float]:
        """Get all recorded metrics."""
        return self.metrics.copy()

    def reset(self):
        """Reset all metrics."""
        self.metrics.clear()
        self.start_times.clear()


@pytest_asyncio.fixture
async def performance_monitor():
    """Provide performance monitoring for tests."""
    monitor = PerformanceMonitor()
    yield monitor
    # Log metrics after test
    if monitor.get_metrics():
        print(f"\n📊 Performance Metrics: {monitor.get_metrics()}")


# Test data generators
class TestDataGenerator:
    """Generate test data for integration testing."""

    @staticmethod
    def generate_user_data(user_id: Optional[int] = None, **kwargs):
        """Generate realistic user test data."""
        import random

        return {
            "id": user_id or random.randint(1000, 9999),
            "username": kwargs.get("username", f"test_user_{random.randint(100, 999)}"),
            "email": kwargs.get("email", f"test{random.randint(100, 999)}@example.com"),
            "is_premium": kwargs.get("is_premium", random.choice([True, False])),
            "is_admin": kwargs.get("is_admin", False),
            "created_at": datetime.now(timezone.utc),
        }

    @staticmethod
    def generate_memory_data(friend_id: int, **kwargs):
        """Generate realistic memory test data."""
        import random

        content_templates = [
            "User enjoys {} in their free time",
            "User works as a {} at a {} company",
            "User recently {} and found it {}",
            "User's favorite {} is {}",
            "User is planning to {} next month",
        ]

        content = kwargs.get("content") or random.choice(content_templates).format(
            random.choice(["hiking", "reading", "coding", "photography", "cooking"]),
            random.choice(["software engineer", "designer", "manager", "analyst"]),
            random.choice(["tech", "finance", "healthcare", "education"]),
            random.choice(["visited", "tried", "learned", "built"]),
            random.choice(["amazing", "challenging", "rewarding", "interesting"]),
        )

        return {
            "friend_id": friend_id,
            "content": content,
            "category": kwargs.get(
                "category", random.choice(["interest", "work", "hobby", "event"])
            ),
            "metadata": kwargs.get("metadata", {"source": "integration_test"}),
            "created_at": kwargs.get("created_at", datetime.now(timezone.utc)),
        }

    @staticmethod
    def generate_event_data(user_id: int, **kwargs):
        """Generate realistic event test data."""
        import random

        titles = [
            "Team Building Activity",
            "Project Planning Session",
            "Weekly Standup Meeting",
            "Company Workshop",
            "Social Gathering",
        ]

        return {
            "title": kwargs.get("title", random.choice(titles)),
            "description": kwargs.get(
                "description", "Test event for integration testing"
            ),
            "start_time": kwargs.get("start_time", datetime.now(timezone.utc)),
            "end_time": kwargs.get(
                "end_time", datetime.now(timezone.utc).replace(hour=lambda x: x + 2)
            ),
            "location": kwargs.get(
                "location", f"Test Location {random.randint(1, 10)}"
            ),
            "created_by": user_id,
            "metadata": kwargs.get("metadata", {"test": True}),
            "created_at": datetime.now(timezone.utc),
        }


@pytest_asyncio.fixture
async def test_data_generator():
    """Provide test data generation utilities."""
    return TestDataGenerator()
