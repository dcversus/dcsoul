"""Shared pytest fixtures for all tests.

Supports both PostgreSQL and SQLite databases.
Includes automatic server management for API tests.
"""

import asyncio
import contextlib
import logging
import os
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Optional

import aiohttp
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.models.memory import Category
from src.infrastructure.database.service import Base


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers", "requires_openai: marks tests as requiring OpenAI API key"
    )


# Use SQLite for tests by default to avoid needing PostgreSQL server
# Can be overridden with TEST_DATABASE_URL environment variable
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///./test.db")

# Convert to async URL if needed
if TEST_DATABASE_URL.startswith("sqlite://"):
    TEST_DATABASE_URL = TEST_DATABASE_URL.replace("sqlite://", "sqlite+aiosqlite://")
elif TEST_DATABASE_URL.startswith("postgresql://"):
    TEST_DATABASE_URL = TEST_DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://"
    )


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Create test database engine (function-scoped to match async event loop)."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=True,
    )

    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Cleanup: drop all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture
async def async_session(test_engine):
    """Create async test database session (function-scoped).

    Each test gets a fresh session. After the test completes,
    any uncommitted changes are rolled back for test isolation.
    """
    async_session_maker = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session_maker() as session:
        yield session
        # Rollback any uncommitted changes after test
        await session.rollback()


@pytest_asyncio.fixture
async def test_categories(async_session):
    """Create test categories for memory tests."""
    categories = [
        Category(
            name="person",
            domain="social",
            full_path="social.person",
            description="Individual profiles",
            icon="👤",
            importance_range_min=100,
            importance_range_max=10000,
        ),
        Category(
            name="tech_domain",
            domain="knowledge",
            full_path="knowledge.tech_domain",
            description="Programming languages",
            icon="💻",
            importance_range_min=1000,
            importance_range_max=5000,
        ),
        Category(
            name="project",
            domain="knowledge",
            full_path="knowledge.project",
            description="Software projects",
            icon="📦",
            importance_range_min=1000,
            importance_range_max=8000,
        ),
    ]

    for cat in categories:
        async_session.add(cat)
    await async_session.commit()

    # Refresh to get IDs
    for cat in categories:
        await async_session.refresh(cat)

    return categories


@pytest_asyncio.fixture(autouse=True)
async def cleanup_test_data(test_engine):
    """Cleanup test data after each test.

    This fixture runs automatically for every test.
    Deletes all data from tables except categories to ensure clean state.
    Silently ignores tables that don't exist yet.

    Note: Using DELETE instead of TRUNCATE to avoid permission issues.
    """
    async_session_maker = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    yield

    # Cleanup after test - ignore missing tables
    # Use DELETE instead of TRUNCATE (requires fewer privileges)
    tables = [
        "memory_links",  # Delete links first due to foreign keys
        "memories",
        "users",
        "messages",
        "facts",
        "stats",
        "lessons",
    ]

    async with async_session_maker() as session:
        # PERF203: try-except within loop is acceptable for test cleanup
        for table in tables:
            with contextlib.suppress(Exception):
                # Table doesn't exist yet, that's fine
                await session.execute(text(f"DELETE FROM {table}"))

        await session.commit()


# ===== Database Setup Fixtures =====


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_test_database():
    """Set up test database with migrations before tests start.

    This fixture runs automatically once per test session to ensure
    the test database is properly migrated before any tests run.
    """
    # Ensure test.db exists and is migrated
    test_db_path = "test.db"

    # Remove existing test database to start fresh
    test_db_file = Path(test_db_path)
    if test_db_file.exists():
        test_db_file.unlink()

    # Set up environment for test database
    original_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

    try:
        # Run migrations on test database
        import subprocess

        result = subprocess.run(
            ["alembic", "upgrade", "head"],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "DATABASE_URL": "sqlite+aiosqlite:///./test.db"},
        )

        if result.returncode != 0:
            print(f"⚠️  Migration warning: {result.stderr}")
        else:
            print("✅ Test database migrations completed")

    except Exception as e:
        print(f"⚠️  Migration setup failed: {e}")
    finally:
        # Restore original DATABASE_URL
        if original_db_url:
            os.environ["DATABASE_URL"] = original_db_url
        elif "DATABASE_URL" in os.environ:
            del os.environ["DATABASE_URL"]


# ===== Server Management Fixtures =====


@pytest.fixture(scope="session")
def test_server_port() -> int:
    """Get a dynamic port for testing to avoid conflicts."""
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest_asyncio.fixture(scope="session")
async def test_server_url(test_server_port: int) -> str:
    """Get the full test server URL."""
    return f"http://localhost:{test_server_port}"


@pytest_asyncio.fixture(scope="session")
async def aiohttp_test_server(test_server_port: int) -> AsyncGenerator[str]:
    """Start and stop aiohttp server for testing.

    This fixture provides:
    - Automatic server startup before tests
    - Dynamic port allocation to avoid conflicts
    - Graceful cleanup after tests complete
    - Health check to ensure server is ready
    """
    # Configure test environment
    os.environ["PORT"] = str(test_server_port)
    os.environ["HOST"] = "localhost"
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
    os.environ["ADMIN_IDS"] = "122657093,196907653"
    os.environ["TEST_MODE"] = "true"
    # Disable Redis and other external services for testing
    os.environ["REDIS_URL"] = ""
    os.environ["METRICS_PORT"] = ""
    # Don't override OPENAI_API_KEY - let it use the real one for LLM Judge tests
    if "OPENAI_API_KEY" not in os.environ:
        os.environ["OPENAI_API_KEY"] = "test-key"  # Dummy key for tests only if not set

    # Suppress noisy logs during testing
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.server").setLevel(logging.WARNING)

    # Create app and runner with minimal initialization
    try:
        from src.api.app import create_app

        app = create_app()

        # Add minimal startup handler to avoid external service connections
        async def minimal_startup(app):
            # Skip migrations - already handled by setup_test_database fixture
            # Skip Redis and other external services for testing
            pass

        app.on_startup.append(minimal_startup)

        runner = aiohttp.web.AppRunner(app)
        await runner.setup()

        # Create site
        site = aiohttp.web.TCPSite(runner, "localhost", test_server_port)
        await site.start()

        # Wait for server to be ready and perform health check
        max_wait = 10  # seconds
        for i in range(max_wait * 10):  # Check every 0.1 seconds
            try:
                async with (
                    aiohttp.ClientSession() as session,
                    session.get(
                        f"http://localhost:{test_server_port}/health",
                        timeout=aiohttp.ClientTimeout(total=1),
                    ) as resp,
                ):
                    if resp.status == 200:
                        break
            except (TimeoutError, aiohttp.ClientError):
                if i % 10 == 0:  # Log every second
                    print(f"Waiting for server to start... ({i // 10}/{max_wait}s)")
                await asyncio.sleep(0.1)
        else:
            await runner.cleanup()
            raise pytest.fail(f"Server failed to start on port {test_server_port}")

        yield f"http://localhost:{test_server_port}"

    finally:
        # Cleanup
        if "runner" in locals():
            await runner.cleanup()
        # Give the OS time to release the port
        await asyncio.sleep(0.1)


@pytest_asyncio.fixture
async def http_client(
    aiohttp_test_server: str,
) -> AsyncGenerator[aiohttp.ClientSession]:
    """Provide HTTP client for testing with base URL configured."""
    async with aiohttp.ClientSession(base_url=aiohttp_test_server) as session:
        yield session


@pytest_asyncio.fixture
async def bot_api_client(http_client: aiohttp.ClientSession):
    """Client specifically for bot API testing.

    Provides a convenient wrapper for the /call endpoint.
    """

    async def call_api(
        message: str,
        user_id: int,
        is_admin: bool = False,
        api_key: Optional[str] = None,
    ):
        """Convenient wrapper for /call endpoint."""
        data = {"message": message, "user_id": user_id, "is_admin": is_admin}
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["X-API-Key"] = api_key

        async with http_client.post("/call", json=data, headers=headers) as resp:
            assert resp.status == 200
            return await resp.json()

    return call_api


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    """Clean up test database files after test session.

    Automatically removes SQLite test databases after tests complete.
    """
    yield

    # Clean up SQLite test databases

    # PERF203: try-except within loop is acceptable for test file cleanup
    # Remove test.db and other SQLite files
    for pattern in ["test.db", "test_*.db", "*.sqlite", "*.sqlite3"]:
        for db_file in Path().glob(pattern):
            with contextlib.suppress(OSError):
                db_file.unlink()
                print(f"Cleaned up test database: {db_file}")

    # Remove journal files
    for pattern in ["*.db-journal", "*.sqlite-journal", "*.sqlite3-journal"]:
        for journal_file in Path().glob(pattern):
            with contextlib.suppress(OSError):
                journal_file.unlink()


@pytest.fixture(scope="session")
def admin_id() -> int:
    """Get the first admin ID from ADMIN_IDS environment variable."""
    admin_ids = os.getenv("ADMIN_IDS", "122657093")
    return int(admin_ids.split(",")[0].strip())


@pytest.fixture(scope="session", autouse=True)
def configure_test_environment():
    """Configure test environment with sensible defaults."""
    # Suppress noisy logs during testing
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.server").setLevel(logging.WARNING)

    # Set test environment variables
    os.environ.setdefault("TEST_MODE", "true")
    os.environ.setdefault("LOG_LEVEL", "WARNING")

    return

    # Cleanup if needed


# Removed problematic test_timeout fixture that was causing pytest to hang
# The asyncio.gather with task cancellation was preventing proper cleanup
