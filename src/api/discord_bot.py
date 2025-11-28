"""
Discord Bot implementation using discord.py
Provides full Discord bot functionality with unified request handling"""

import asyncio
import logging
import os
from typing import Optional

from src.core.services.discord_service import DiscordService
from src.core.services.migration_service import check_migrations
from src.infrastructure.cache.redis_service import redis_service
from src.infrastructure.database.service import engine

logger = logging.getLogger(__name__)

# Global Discord service instance
discord_service: Optional[DiscordService] = None


def get_discord_service() -> Optional[DiscordService]:
    """Get the global Discord service instance."""
    return discord_service


async def setup_discord_bot() -> bool:
    """Initialize and start the Discord bot."""
    global discord_service

    # Check if Discord bot token is available with legacy support
    # Support for new DISCORD_TOKEN with fallback to legacy DISCORD_BOT_TOKEN
    if not (os.getenv("DISCORD_TOKEN") or os.getenv("DISCORD_BOT_TOKEN")):
        logger.info(
            "DISCORD_TOKEN not found, Discord integration disabled "
            "(legacy DISCORD_BOT_TOKEN also supported)"
        )
        return False

    try:
        # Initialize Discord service
        discord_service = DiscordService()

        if not discord_service.initialize():
            logger.error("Failed to initialize Discord service")
            return False

        # Start the Discord bot
        if await discord_service.start():
            logger.info("Discord bot started successfully")
            return True
        else:
            logger.error("Failed to start Discord bot")
            return False

    except Exception as e:
        logger.error(f"Error setting up Discord bot: {e}")
        return False


async def stop_discord_bot() -> None:
    """Stop the Discord bot gracefully."""
    global discord_service

    if discord_service:
        try:
            await discord_service.stop()
            logger.info("Discord bot stopped gracefully")
        except Exception as e:
            logger.error(f"Error stopping Discord bot: {e}")
        finally:
            discord_service = None


async def run_discord_bot() -> None:
    """Run Discord bot as standalone service."""
    logger.info("Starting Discord bot service")

    # Check migrations
    await check_migrations(engine)

    # Connect services
    await redis_service.connect()

    # Initialize and start Discord bot
    if await setup_discord_bot():
        try:
            # Keep the bot running
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down Discord bot...")
        finally:
            await stop_discord_bot()
    else:
        logger.error("Failed to start Discord bot")
        await stop_discord_bot()


# Export functions for external use
__all__ = [
    "get_discord_service",
    "run_discord_bot",
    "setup_discord_bot",
    "stop_discord_bot",
]
