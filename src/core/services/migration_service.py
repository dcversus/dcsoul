"""Database migration check service.

SIMPLE RULES:
1. Check if migrations are up to date
2. If PostgreSQL and not production: AUTO-MIGRATE
3. If SQLite or production: FAIL with clear error message
4. Tell user exactly what to run

Works everywhere:
- ✅ Local development (PostgreSQL: auto-migrate, SQLite: manual)
- ✅ Staging (PostgreSQL: auto-migrate)
- ✅ Production (PostgreSQL: manual for safety)
"""

import logging
import os
import sys
from subprocess import run

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)


def should_auto_migrate() -> bool:
    """
    Determine if we should auto-migrate based on database type and environment.

    Returns:
        True if we should auto-migrate (PostgreSQL and not production)
        False if manual migration is required (SQLite or production)
    """
    # Check database type from DATABASE_URL
    database_url = os.getenv("DATABASE_URL", "")

    # Don't auto-migrate SQLite
    if "sqlite" in database_url.lower():
        return False

    # Don't auto-migrate in production (check BASE_URL or environment)
    base_url = os.getenv("BASE_URL", "")
    env = os.getenv("ENV", "").lower()

    # Production indicators
    if (
        base_url
        and "example.com" not in base_url
        and "localhost" not in base_url
        and "127.0.0.1" not in base_url
    ) or env in ("prod", "production"):
        return False

    # Auto-migrate for PostgreSQL in development/staging
    if "postgresql" in database_url.lower() or "postgres" in database_url.lower():
        return True

    return False


async def check_migrations(engine: AsyncEngine) -> bool:
    """
    Check if database migrations are up to date.

    FAILS FAST with clear error message if migrations needed.

    Returns:
        True if migrations are up to date
        False if migrations needed (exits with clear error)
    """

    # Get alembic config
    try:
        alembic_cfg = Config("alembic.ini")
        script_dir = ScriptDirectory.from_config(alembic_cfg)
    except FileNotFoundError:
        logger.warning("⚠️  alembic.ini not found - assuming fresh database")
        return True

    # Get current revision from database
    try:
        async with engine.connect() as conn:
            current_rev = await conn.run_sync(
                lambda sync_conn: MigrationContext.configure(
                    sync_conn
                ).get_current_revision()
            )

        # Get head revision from scripts
        head_rev = script_dir.get_current_head()

        if current_rev == head_rev:
            logger.info(f"✅ Database migrations up to date: {current_rev}")
            return True

        # Database needs migration
        if should_auto_migrate():
            # Auto-migrate for PostgreSQL in non-production
            logger.info("🔄 Auto-migrating database (PostgreSQL detected)...")
            logger.info(f"Current: {current_rev} → Latest: {head_rev}")

            # Run alembic upgrade
            try:
                result = run(
                    ["alembic", "upgrade", "head"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if result.returncode == 0:
                    logger.info("✅ Auto-migration completed successfully!")
                    return True
                else:
                    logger.error(f"❌ Auto-migration failed: {result.stderr}")
                    logger.error("Please run migrations manually:")
                    logger.error("    alembic upgrade head")
                    sys.exit(1)
            except Exception as e:
                logger.error(f"❌ Auto-migration failed: {e}")
                logger.error("Please run migrations manually:")
                logger.error("    alembic upgrade head")
                sys.exit(1)
        else:
            # Manual migration required for SQLite or production
            logger.error("=" * 80)
            logger.error("❌ DATABASE MIGRATION REQUIRED")
            logger.error("=" * 80)
            logger.error(f"Current database revision: {current_rev}")
            logger.error(f"Latest migration revision: {head_rev}")
            logger.error("")

            # Provide specific instructions based on database type
            database_url = os.getenv("DATABASE_URL", "")
            if "sqlite" in database_url.lower():
                logger.error("SQLite detected - manual migration required:")
                logger.error("    alembic upgrade head")
            else:
                logger.error(
                    "Production environment detected - manual migration required:"
                )
                logger.error("    alembic upgrade head")
                logger.error("")
                logger.error("Or in Kubernetes:")
                logger.error("")
                logger.error(
                    "    kubectl exec -n <namespace> <pod-name> -- alembic upgrade head"
                )

            logger.error("")
            logger.error("=" * 80)

            # Exit immediately to prevent bot from starting with wrong schema
            sys.exit(1)

    except FileNotFoundError:
        logger.warning("⚠️  alembic.ini not found - skipping migration check")
        logger.warning("   (This is expected in development without migrations)")
        return True

    except Exception as e:
        logger.error(f"❌ Failed to check migrations: {e}")
        logger.error("   Bot startup blocked for safety")
        sys.exit(1)


# Export functions
__all__ = ["check_migrations", "should_auto_migrate"]
