"""
DCMAIDBot - Unified Entry Point
Automatically detects and runs in the appropriate mode:
- Production webhook mode (if WEBHOOK_URL is set)
- Development webhook mode (if BOT_TOKEN is set but no WEBHOOK_URL)
- API-only mode (if no BOT_TOKEN)
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import TypedDict

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

# Load environment variables from .env file
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass  # dotenv not available, continue without it

from src.api import create_app
from src.core.services.llm_service import LLMService
from src.core.services.migration_service import check_migrations
from src.core.services.prometheus_metrics_service import init_metrics_service
from src.core.services.thoughts_background_service import ThoughtsBackgroundService
from src.infrastructure.cache.redis_service import RedisService
from src.infrastructure.database.service import engine
from src.observability.status.enhanced import EnhancedStatusService

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class Config(TypedDict):
    mode: str
    features: dict[str, bool]
    errors: list[str]


def load_environment() -> Config:
    """Load and validate environment configuration."""
    # Set default DATABASE_URL if not provided
    if not os.getenv("DATABASE_URL"):
        os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./dcmaidbot.db"
        logger.info("Using default SQLite database: dcmaidbot.db")

    # Set default WEBHOOK_URL if not provided
    if not os.getenv("WEBHOOK_URL"):
        os.environ["WEBHOOK_URL"] = "/webhook"
        logger.info("Using default webhook path: /webhook")

    config: Config = {
        "mode": "unknown",
        "features": {
            "telegram": bool(os.getenv("BOT_TOKEN")),
            "discord": bool(os.getenv("DISCORD_BOT_TOKEN")),
            "webhook": bool(
                os.getenv("BOT_TOKEN")
            ),  # Webhook available if BOT_TOKEN is set
            "api": True,  # Always available
            "metrics": bool(os.getenv("METRICS_PORT")),
            "redis": bool(os.getenv("REDIS_URL")),
            "database": True,  # Always true since we set default
        },
        "errors": [],
    }

    # Determine mode
    if os.getenv("BOT_TOKEN"):
        if os.getenv("BASE_URL"):
            config["mode"] = "production_webhook"
            logger.info("Production webhook mode detected")
        else:
            config["mode"] = "development_webhook"
            logger.info("Development mode detected (polling)")
    else:
        config["mode"] = "api_only"
        logger.info("API-only mode detected")

    # Validate required configs
    if config["features"]["telegram"] and not os.getenv("ADMIN_IDS"):
        config["errors"].append("ADMIN_IDS is required when BOT_TOKEN is set")

    return config


def run_production_webhook() -> None:
    """Run in production webhook mode."""
    from aiohttp import web

    load_environment()

    # Create app
    app = create_app()

    # Setup bot with webhook
    # Note: Bot setup is handled by aiogram automatically based on WEBHOOK_URL env var

    # If WEBHOOK_FULL_URL is set (constructed from BASE_URL + WEBHOOK_URL), use it
    if os.getenv("WEBHOOK_FULL_URL"):
        os.environ["WEBHOOK_URL"] = os.getenv("WEBHOOK_FULL_URL")
        logger.info(f"Using webhook URL: {os.getenv('WEBHOOK_FULL_URL')}")

    # Add startup handler for async setup
    async def on_startup(app):
        # await check_migrations(engine)  # Temporarily disabled for debugging

        # Initialize Redis service
        redis = RedisService()
        await redis.connect()
        app.redis = redis  # Store in app for cleanup

        # Initialize token tracking session counters
        try:
            from src.core.services.token_tracking_service import (
                get_token_tracking_service,
            )

            token_service = get_token_tracking_service()
            await token_service.init_session_counters()
            logger.info("Token tracking session counters initialized")
        except Exception as e:
            logger.error(f"Failed to initialize token tracking: {e}")

        # Initialize Prometheus metrics
        metrics_service = init_metrics_service(redis)
        await metrics_service.start_background_updates()

        # Setup Prometheus routes
        from src.api.handlers.prometheus import setup_prometheus_routes

        setup_prometheus_routes(app)

        logger.info("Prometheus metrics initialized at /metrics")

        # Initialize Discord bot if available
        if os.getenv("DISCORD_BOT_TOKEN"):
            try:
                from src.api.discord_bot import setup_discord_bot

                if await setup_discord_bot():
                    logger.info("Discord bot initialized successfully")
                else:
                    logger.warning("Discord bot failed to initialize")
            except Exception as e:
                logger.error(f"Failed to setup Discord bot: {e}")

        # Initialize enhanced status system with thoughts generation
        try:
            # Initialize enhanced status service directly
            status_service = EnhancedStatusService(db_engine=engine)

            # Trigger initial version thoughts if changelog is available
            try:
                from pathlib import Path

                changelog_path = Path("CHANGELOG.md")
                with changelog_path.open() as f:
                    changelog_content: str = f.read()

                # Generate system status to pass to enhanced status service
                system_status = {
                    "database": {"connected": True},
                    "version": status_service.get_version_info(),
                    "system": status_service.get_system_info(),
                    "changelog": changelog_content,
                }

                # Generate initial version thoughts using enhanced status service
                await status_service.generate_version_thoughts(
                    system_status=system_status
                )

                logger.info(
                    "🧠 Enhanced status system initialized with thoughts generation"
                )
            except FileNotFoundError:
                logger.warning(
                    "⚠️ CHANGELOG.md not found - version thoughts will not be generated"
                )
            except Exception as e:
                logger.error(f"Failed to generate initial version thoughts: {e}")

        except Exception as e:
            logger.error(f"Failed to initialize enhanced status system: {e}")
            # Continue without enhanced status system - basic functionality will work

    # Add shutdown handler for cleanup
    async def on_cleanup(app):
        # Stop Discord bot if running
        if os.getenv("DISCORD_BOT_TOKEN"):
            try:
                from src.api.discord_bot import stop_discord_bot

                await stop_discord_bot()
                logger.info("Discord bot stopped")
            except Exception as e:
                logger.error(f"Failed to stop Discord bot: {e}")

        # Get Redis service from app or create new instance for cleanup
        redis = getattr(app, "redis", None)
        if redis:
            await redis.disconnect()
        logger.info("Services cleaned up")

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    # Start server
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))

    logger.info(f"Starting production server on {host}:{port}")

    web.run_app(app, host=host, port=port)


def run_development_webhook() -> None:
    """Run in development webhook mode."""
    from aiohttp import web

    load_environment()

    # Create app
    app = create_app()

    # Add startup handler for async setup
    async def on_startup(app):
        # await check_migrations(engine)  # Temporarily disabled for debugging

        # Initialize Redis service
        redis = RedisService()
        await redis.connect()
        app.redis = redis  # Store in app for cleanup

        # Initialize token tracking session counters
        try:
            from src.core.services.token_tracking_service import (
                get_token_tracking_service,
            )

            token_service = get_token_tracking_service()
            await token_service.init_session_counters()
            logger.info("Token tracking session counters initialized")
        except Exception as e:
            logger.error(f"Failed to initialize token tracking: {e}")

        # Initialize Prometheus metrics
        metrics_service = init_metrics_service(redis)
        await metrics_service.start_background_updates()

        # Setup Prometheus routes
        from src.api.handlers.prometheus import setup_prometheus_routes

        setup_prometheus_routes(app)

        logger.info("Prometheus metrics initialized at /metrics")

        # Initialize enhanced status system with thoughts generation
        try:
            # Initialize enhanced status service directly
            status_service = EnhancedStatusService(db_engine=engine)

            # Trigger initial version thoughts if changelog is available
            try:
                from pathlib import Path

                changelog_path = Path("CHANGELOG.md")
                with changelog_path.open() as f:
                    changelog_content: str = f.read()

                # Generate system status to pass to enhanced status service
                system_status = {
                    "database": {"connected": True},
                    "version": status_service.get_version_info(),
                    "system": status_service.get_system_info(),
                    "changelog": changelog_content,
                }

                # Generate initial version thoughts using enhanced status service
                await status_service.generate_version_thoughts(
                    system_status=system_status
                )

                logger.info(
                    "🧠 Enhanced status system initialized with thoughts generation"
                )
            except FileNotFoundError:
                logger.warning(
                    "⚠️ CHANGELOG.md not found - version thoughts will not be generated"
                )
            except Exception as e:
                logger.error(f"Failed to generate initial version thoughts: {e}")

        except Exception as e:
            logger.error(f"Failed to initialize enhanced status system: {e}")
            # Continue without enhanced status system - basic functionality will work

    app.on_startup.append(on_startup)

    # Start server
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))

    logger.info(f"Starting development server on {host}:{port}")
    logger.info("API endpoint: http://localhost:8080/call")

    web.run_app(app, host=host, port=port)


def run_api_only() -> None:
    """Run in API-only mode (no Telegram integration)."""
    from aiohttp import web

    load_environment()

    # Create app
    app = create_app()

    # Add startup handler for async setup
    async def on_startup(app):
        # await check_migrations(engine)  # Temporarily disabled for debugging

        # Initialize Redis service
        redis = RedisService()
        await redis.connect()
        app.redis = redis  # Store in app for cleanup

        # Initialize enhanced status system with thoughts generation
        try:
            # Initialize enhanced status service directly
            status_service = EnhancedStatusService(db_engine=engine)

            # Trigger initial version thoughts if changelog is available
            try:
                from pathlib import Path

                changelog_path = Path("CHANGELOG.md")
                with changelog_path.open() as f:
                    changelog_content: str = f.read()

                # Generate system status to pass to enhanced status service
                system_status = {
                    "database": {"connected": True},
                    "version": status_service.get_version_info(),
                    "system": status_service.get_system_info(),
                    "changelog": changelog_content,
                }

                # Generate initial version thoughts using enhanced status service
                await status_service.generate_version_thoughts(
                    system_status=system_status
                )

                logger.info(
                    "🧠 Enhanced status system initialized with thoughts generation"
                )
            except FileNotFoundError:
                logger.warning(
                    "⚠️ CHANGELOG.md not found - version thoughts will not be generated"
                )
            except Exception as e:
                logger.error(f"Failed to generate initial version thoughts: {e}")

        except Exception as e:
            logger.error(f"Failed to initialize enhanced status system: {e}")
            # Continue without enhanced status system - basic functionality will work

    app.on_startup.append(on_startup)

    # Start server
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))

    logger.info(f"Starting API-only server on {host}:{port}")
    logger.info("Available endpoints:")
    logger.info("  POST /call - Bot API for testing")
    logger.info("  GET /health - Health check")
    logger.info("  GET /api/version - Version info")

    web.run_app(app, host=host, port=port)


async def run_polling() -> None:
    """Run in polling mode (legacy)."""
    from src.api.bot import run_bot

    logger.info("Starting bot in polling mode")

    # Check migrations - fail fast if not up to date
    await check_migrations(engine)

    # Initialize Redis service
    redis = RedisService()
    await redis.connect()

    # Initialize metrics service
    metrics_service = init_metrics_service(redis)
    await metrics_service.start_background_updates()

    # Initialize enhanced status system with thoughts generation
    try:
        # Initialize LLM service
        llm_service = LLMService()

        # Initialize enhanced status service (observability)
        # Not used directly but initializes observability infrastructure
        _ = EnhancedStatusService(db_engine=engine)

        # Initialize thoughts background service with dependencies
        thoughts_background_service = ThoughtsBackgroundService(
            llm_service=llm_service,
            redis_service=redis,
        )

        # Start background thoughts generation tasks
        await thoughts_background_service.start_background_tasks()

        # Trigger initial version thoughts if changelog is available
        try:
            from pathlib import Path

            changelog_path = Path("CHANGELOG.md")
            with changelog_path.open() as f:
                changelog_content: str = f.read()

            # Get current version for version thoughts
            from src.observability.status.service import (
                extract_version_from_pyproject,
            )

            current_version = extract_version_from_pyproject()

            # Generate initial version thoughts
            await thoughts_background_service.trigger_version_thoughts(
                changelog_content=changelog_content, version=current_version
            )

            logger.info("Enhanced status system initialized with thoughts generation")
        except FileNotFoundError:
            logger.warning(
                "CHANGELOG.md not found - version thoughts will not be generated"
            )
        except Exception as e:
            logger.error(f"Failed to generate initial version thoughts: {e}")

    except Exception as e:
        logger.error(f"Failed to initialize enhanced status system: {e}")
        # Continue without enhanced status system - basic functionality will work

    # Run bot
    await run_bot()


def print_startup_banner(config: Config) -> bool:
    """Print startup banner with configuration."""
    print("\n" + "=" * 60)
    print("🤖 DCMAIDBot - AI Assistant with Emotional Intelligence")
    print("=" * 60)

    print(f"\n📋 Mode: {config['mode']}")
    print("\n✅ Enabled Features:")
    for feature, enabled in config["features"].items():
        status = "✅" if enabled else "❌"
        print(f"  {status} {feature.capitalize()}")

    if config["errors"]:
        print("\n❌ Configuration Errors:")
        for error in config["errors"]:
            print(f"  • {error}")
        print("\n💡 Please fix these errors before starting!")
        return False

    print("\n" + "=" * 60)
    return True


def main() -> None:
    """Main entry point."""
    # Load and validate configuration
    config = load_environment()

    # Print startup banner
    if not print_startup_banner(config):
        sys.exit(1)

    # Run in appropriate mode
    try:
        if config["mode"] == "production_webhook":
            run_production_webhook()
        elif config["mode"] == "development_webhook":
            run_development_webhook()
        elif config["mode"] == "api_only":
            run_api_only()
        elif config["mode"] == "polling":
            # Only polling mode needs async context
            asyncio.run(run_polling())
        else:
            logger.error("Unknown mode detected")
            sys.exit(1)
    except KeyboardInterrupt:
        logger.info("\nShutting down gracefully...")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    # Check for legacy mode
    if os.getenv("USE_POLLING"):
        print("WARNING: USE_POLLING is deprecated. Use WEBHOOK_URL for webhook mode.")
        asyncio.run(run_polling())
    else:
        main()
