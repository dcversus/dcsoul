"""Database configuration and session management with comprehensive type safety.

Supports both SQLite for development/testing and PostgreSQL for production.
PRP-003: PostgreSQL Database Foundation implementation with SQLite compatibility.
"""

import os
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


# Use a simple approach that works across Python versions
async def get_next_from_generator(agen: AsyncGenerator[AsyncSession]) -> AsyncSession:
    """Get next item from async generator, compatible with all Python versions."""
    return await agen.__anext__()


# Database configuration - Supports SQLite for development and PostgreSQL for production
DEFAULT_POSTGRES_URL = (
    "postgresql+psycopg://dcmaidbot:password@localhost:5432/dcmaidbot_test"
)
DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///./dcmaidbot_test.db"

# Choose appropriate default based on environment
# Default to SQLite for local development, PostgreSQL for production
if os.getenv("ENVIRONMENT") == "production":
    DEFAULT_URL = DEFAULT_POSTGRES_URL
else:
    DEFAULT_URL = DEFAULT_SQLITE_URL

DATABASE_URL: str = os.getenv("DATABASE_URL", DEFAULT_URL)

# Validate database URL format - Support both SQLite and PostgreSQL with async drivers
SUPPORTED_SCHEMES = ("sqlite+aiosqlite://", "postgresql+psycopg://")
if not any(DATABASE_URL.startswith(scheme) for scheme in SUPPORTED_SCHEMES):
    raise ValueError(
        f"DATABASE_URL must start with one of: {', '.join(SUPPORTED_SCHEMES)}. "
        f"Got: {DATABASE_URL.split('://')[0] if '://' in DATABASE_URL else 'invalid format'}. "
        "Note: Async drivers required - use sqlite+aiosqlite:// or postgresql+psycopg://"
    )

# Database-specific configuration
is_sqlite = DATABASE_URL.startswith("sqlite+aiosqlite://")
is_postgresql = DATABASE_URL.startswith("postgresql+psycopg://")

# Create async engine with database-specific configuration
engine_kwargs: dict[str, object] = {
    "echo": os.getenv("DATABASE_DEBUG", "false").lower() == "true",
    "future": True,
}

if is_postgresql:
    # PostgreSQL-specific settings for production
    engine_kwargs.update(
        {
            "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
            "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
            "pool_pre_ping": True,
            "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "3600")),  # 1 hour
        }
    )
elif is_sqlite:
    # SQLite-specific settings for development/testing
    engine_kwargs.update(
        {
            "pool_pre_ping": False,  # SQLite doesn't support connection pooling in the same way
            "connect_args": {
                "check_same_thread": False,  # Allow multiple threads for SQLite
                "timeout": 20,  # Set timeout for SQLite locks
            },
        }
    )

engine: AsyncEngine = create_async_engine(DATABASE_URL, **engine_kwargs)

# Create session factory with optimal configuration
AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=True,
    autocommit=False,
)


class Base(DeclarativeBase):
    """
    Base model class for all SQLAlchemy models.

    All PRP-003 models (User, Message, Fact, Stat) inherit from this base class.
    """


async def get_session() -> AsyncGenerator[AsyncSession]:
    """
    Get a database session for async operations.

    Returns:
        AsyncSession: Database session with proper transaction management

    Usage:
        async with get_session() as session:
            # Use session for database operations
            result = await session.execute(query)
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health() -> bool:
    """
    Check if database connection is healthy.

    Returns:
       bool: True if connection is healthy, False otherwise
    """
    try:
        session_gen = get_session()
        session = await get_next_from_generator(session_gen)

        try:
            await session.execute(text("SELECT 1"))
            return True
        finally:
            await session.close()
    except Exception:
        return False


async def get_database_info() -> dict[str, str]:
    """
    Get database connection information for monitoring.

    Returns:
        Dict[str, str]: Database connection information
    """
    # Determine database type and format URL appropriately
    if is_sqlite:
        # For SQLite, show the database file path or hide if in memory
        if DATABASE_URL == "sqlite+aiosqlite:///:memory:":
            url_display = ":memory:"
        else:
            # Extract the database file path from SQLite URL
            url_display = (
                DATABASE_URL.split("///")[-1] if "///" in DATABASE_URL else "hidden"
            )
        driver = "sqlite"
    elif is_postgresql:
        # For PostgreSQL, show host and database but hide credentials
        if "@" in DATABASE_URL:
            url_display = DATABASE_URL.split("@")[
                1
            ]  # Show host:port/db but hide user:pass
        else:
            url_display = "hidden"
        driver = DATABASE_URL.split("+")[0] if "+" in DATABASE_URL else "postgresql"
    else:
        url_display = "hidden"
        driver = "unknown"

    return {
        "url": url_display,
        "driver": driver,
        "debug": str(os.getenv("DATABASE_DEBUG", "false").lower() == "true"),
        "database_type": "sqlite" if is_sqlite else "postgresql",
        "pool_size": os.getenv("DB_POOL_SIZE", "10")
        if is_postgresql
        else "N/A (SQLite)",
        "max_overflow": os.getenv("DB_MAX_OVERFLOW", "20")
        if is_postgresql
        else "N/A (SQLite)",
    }


class DatabaseConfig:
    """
    Configuration container for database settings.

    Provides type-safe access to database configuration values.
    Supports both SQLite and PostgreSQL database types.
    """

    def __init__(self) -> None:
        self._url: str = DATABASE_URL
        self._debug: bool = os.getenv("DATABASE_DEBUG", "false").lower() == "true"
        self._is_sqlite: bool = is_sqlite
        self._is_postgresql: bool = is_postgresql

        # Only set PostgreSQL-specific config if using PostgreSQL
        if self._is_postgresql:
            self._pool_size = int(os.getenv("DB_POOL_SIZE", "10"))
            self._max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "20"))
            self._pool_recycle = int(os.getenv("DB_POOL_RECYCLE", "3600"))
        else:
            self._pool_size = 0  # Not applicable for SQLite
            self._max_overflow = 0  # Not applicable for SQLite
            self._pool_recycle = 0  # Not applicable for SQLite

    @property
    def url(self) -> str:
        """Get database URL."""
        return self._url

    @property
    def is_debug(self) -> bool:
        """Check if debug mode is enabled."""
        return self._debug

    @property
    def database_type(self) -> str:
        """Get database type."""
        return "sqlite" if self._is_sqlite else "postgresql"

    @property
    def is_sqlite(self) -> bool:
        """Check if using SQLite."""
        return self._is_sqlite

    @property
    def is_postgresql(self) -> bool:
        """Check if using PostgreSQL."""
        return self._is_postgresql

    @property
    def pool_size(self) -> int:
        """Get connection pool size (PostgreSQL only)."""
        return self._pool_size if self._is_postgresql else 0

    @property
    def max_overflow(self) -> int:
        """Get maximum overflow connections (PostgreSQL only)."""
        return self._max_overflow if self._is_postgresql else 0

    @property
    def pool_recycle(self) -> int:
        """Get connection recycle time in seconds (PostgreSQL only)."""
        return self._pool_recycle if self._is_postgresql else 0


# Global configuration instance
db_config = DatabaseConfig()
