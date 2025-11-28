"""
Telegram Bot implementation using aiogram
Provides polling mode support for development and fallback scenarios"""

import asyncio
import logging
import os
from typing import TYPE_CHECKING, Optional

from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from src.api.handlers.call import call_handler
from src.api.telegram_types import create_unified_request_from_telegram
from src.infrastructure.database.service import AsyncSessionLocal

try:
    from src.observability.analytics.service import analytics
except ImportError:
    # Fallback for when analytics service is not available
    analytics = None

if TYPE_CHECKING:
    from src.core.types.shared_types import JSONValue
else:
    try:
        from src.core.types.shared_types import JSONValue
    except ImportError:
        # Fallback type definition
        from typing import Any, Union

        JSONValue = Union[str, int, float, bool, None, dict[str, Any], list[Any]]

# Temporarily disabled old friends handlers - using robo-friendship system
# from src.api.handlers.friends import (
#     handle_accept_request,
#     handle_add_friend,
#     handle_friends_list,
#     handle_pending_requests,
#     handle_remove_friend,
# )

logger = logging.getLogger(__name__)

# Global bot and dispatcher instances
bot: Optional[Bot] = None
dp: Optional[Dispatcher] = None


def get_bot() -> Optional[Bot]:
    """Get the global bot instance."""
    return bot


def get_dispatcher() -> Optional[Dispatcher]:
    """Get the global dispatcher instance."""
    return dp


async def setup_handlers(dispatcher: Dispatcher) -> None:
    """Setup bot handlers."""

    # Friends System handlers temporarily disabled - using robo-friendship system
    # dispatcher.message.register(handle_add_friend, F.text.startswith("/add_friend"))
    # dispatcher.message.register(handle_friends_list, F.text.startswith("/friends"))
    # dispatcher.message.register(
    #     handle_pending_requests, F.text.startswith("/pending_requests")
    # )
    # dispatcher.message.register(
    #     handle_accept_request, F.text.startswith("/accept_request")
    # )
    # dispatcher.message.register(
    #     handle_remove_friend, F.text.startswith("/remove_friend")
    # )

    # Register message handler for all text messages
    @dispatcher.message()
    async def handle_message(message: types.Message) -> None:
        """Handle incoming messages by forwarding to call handler."""
        try:
            if not message.from_user or not message.text:
                return

            # Create database session and unified request
            async with AsyncSessionLocal() as session:
                unified_request = create_unified_request_from_telegram(message, session)

                # Call the main handler
                response = await call_handler(unified_request)
                response_data: dict[str, JSONValue] = await response.json()

                # Send response back to user
                if response_data.get("response"):
                    await message.answer(
                        response_data["response"], parse_mode=ParseMode.HTML
                    )

        except Exception as e:
            user_id = message.from_user.id if message.from_user else "unknown"
            logger.error(f"Error handling message from {user_id}: {e}", exc_info=True)
            await message.answer(
                "❌ Sorry, I encountered an error while processing your message."
            )

    # Register command handlers
    @dispatcher.message(commands=["start"])
    async def handle_start(message: types.Message) -> None:
        """Handle /start command."""
        try:
            if not message.from_user:
                return

            # Create database session and unified request
            async with AsyncSessionLocal() as session:
                # Create a message object with the command
                start_message = types.Message.model_validate(
                    {**message.model_dump(), "text": "/start"}
                )
                unified_request = create_unified_request_from_telegram(
                    start_message, session
                )

                response = await call_handler(unified_request)
                response_data: dict[str, JSONValue] = await response.json()

                if response_data.get("response"):
                    await message.answer(
                        response_data["response"], parse_mode=ParseMode.HTML
                    )

        except Exception as e:
            user_id = message.from_user.id if message.from_user else "unknown"
            logger.error(f"Error handling /start from {user_id}: {e}", exc_info=True)
            await message.answer(
                "❌ Sorry, I encountered an error while processing your request."
            )

    @dispatcher.message(commands=["help"])
    async def handle_help(message: types.Message) -> None:
        """Handle /help command."""
        try:
            if not message.from_user:
                return

            # Create database session and unified request
            async with AsyncSessionLocal() as session:
                # Create a message object with the command
                help_message = types.Message.model_validate(
                    {**message.model_dump(), "text": "/help"}
                )
                unified_request = create_unified_request_from_telegram(
                    help_message, session
                )

                response = await call_handler(unified_request)
                response_data: dict[str, JSONValue] = await response.json()

                if response_data.get("response"):
                    await message.answer(
                        response_data["response"], parse_mode=ParseMode.HTML
                    )

        except Exception as e:
            user_id = message.from_user.id if message.from_user else "unknown"
            logger.error(f"Error handling /help from {user_id}: {e}", exc_info=True)
            await message.answer(
                "❌ Sorry, I encountered an error while processing your request."
            )

    @dispatcher.message(commands=["status"])
    async def handle_status(message: types.Message) -> None:
        """Handle /status command."""
        try:
            if not message.from_user:
                return

            # Create database session and unified request
            async with AsyncSessionLocal() as session:
                # Create a message object with the command
                status_message = types.Message.model_validate(
                    {**message.model_dump(), "text": "/status"}
                )
                unified_request = create_unified_request_from_telegram(
                    status_message, session
                )

                response = await call_handler(unified_request)
                response_data: dict[str, JSONValue] = await response.json()

                if response_data.get("response"):
                    # For status command, we might want to format it better for Telegram
                    status_text: str = response_data["response"]
                    # Split long messages to avoid Telegram limits
                    if len(status_text) > 4000:
                        chunks: bool = [
                            status_text[i : i + 4000]
                            for i in range(0, len(status_text), 4000)
                        ]
                        for i, chunk in enumerate(chunks):
                            if i == 0:
                                await message.answer(chunk, parse_mode=ParseMode.HTML)
                            else:
                                await message.answer(chunk, parse_mode=ParseMode.HTML)
                            await asyncio.sleep(0.5)  # Small delay between messages
                    else:
                        await message.answer(status_text, parse_mode=ParseMode.HTML)

        except Exception as e:
            user_id = message.from_user.id if message.from_user else "unknown"
            logger.error(f"Error handling /status from {user_id}: {e}", exc_info=True)
            await message.answer(
                "❌ Sorry, I encountered an error while processing your request."
            )

    # Track command usage with analytics
    @dispatcher.message()
    async def track_analytics(message: types.Message) -> None:
        """Track message and command usage in analytics."""
        if not analytics:
            return

        try:
            # Extract command if present
            command = None
            if message.text and message.text.startswith("/"):
                command = message.text.split()[0].lower()

            if command and hasattr(analytics, "track_command"):
                analytics.track_command(command, "success")
            elif hasattr(analytics, "track_message"):
                analytics.track_message("text_message", "success")

        except Exception as e:
            logger.error(f"Error tracking analytics: {e}")


async def run_bot() -> None:
    """Initialize and run the Telegram bot in polling mode."""
    global bot, dp

    # Get bot token from environment with legacy support
    # Support for new TG_TOKEN with fallback to legacy BOT_TOKEN
    bot_token = os.getenv("TG_TOKEN") or os.getenv("BOT_TOKEN")
    if not bot_token:
        logger.error(
            "TG_TOKEN environment variable is required for polling mode "
            "(legacy BOT_TOKEN also supported)"
        )
        raise ValueError("TG_TOKEN is required")

    # Initialize bot
    bot = Bot(
        token=bot_token,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML,
        ),
    )

    # Initialize dispatcher with memory storage
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Setup handlers
    await setup_handlers(dp)

    # Setup bot info
    bot_info = await bot.get_me()
    logger.info(f"Starting bot: @{bot_info.username} (ID: {bot_info.id})")

    # Track bot startup in analytics
    if analytics and hasattr(analytics, "track_command"):
        analytics.track_command("bot_startup_polling", "success")

    try:
        # Start polling
        logger.info("Starting polling mode...")
        await dp.start_polling(
            bot,
            handle_signals=False,  # Let main.py handle signals
            close_loop=False,  # Let main.py handle loop cleanup
        )
    finally:
        # Cleanup
        logger.info("Shutting down bot...")
        await bot.session.close()
        if analytics and hasattr(analytics, "track_command"):
            analytics.track_command("bot_shutdown_polling", "success")


async def stop_bot() -> None:
    """Stop the bot gracefully."""
    global bot, dp

    if dp:
        await dp.stop_polling()
    if bot:
        await bot.session.close()

    logger.info("Bot stopped gracefully")


# Export functions for external use
__all__ = ["get_bot", "get_dispatcher", "run_bot", "stop_bot"]
