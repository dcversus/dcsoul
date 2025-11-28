"""Interaction Tool - Unified interaction interface for all platforms

Provides emoji reactions, message interactions, and platform-specific features
"""

import logging
import os
from typing import Union

from aiogram import Bot
from aiogram.types import ReactionTypeEmoji
from aiohttp import ClientSession
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.types.interaction_types import (
    InteractionAction,
    InteractionResult,
    InteractionStatus,
    MessageActionResult,
    MessageCopyOptions,
    PlatformFeatures,
    PlatformInput,
    PlatformTarget,
    PlatformType,
    PollOptions,
    PollResult,
    QuizOptions,
    QuizResult,
    ReactionInput,
    ReactionResult,
)

from src.infrastructure.database.service import get_db_session

logger = logging.getLogger(__name__)


class InteractionTool:
    """Unified interaction tool for Telegram, Discord, and HTTP platforms."""

    def __init__(self, session: Union[AsyncSession, None] = None) -> None:
        """
        Initialize interaction tool with optional database session.

        Args:
            session: SQLAlchemy async session for database operations
        """
        self.session = session
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.ddg_api_key = os.getenv("DDG_API_KEY")
        self.telegram_bot: Union[Bot, None] = None
        self.discord_bot: Union[object, None] = None  # Discord bot client
        self.http_base_url: Union[str, None] = None

    def set_platforms(
        self,
        telegram_bot: Union[Bot, None] = None,
        discord_bot: Union[object, None] = None,
        http_base_url: Union[str, None] = None,
    ) -> None:
        """
        Set platform instances for interactions.

        Args:
            telegram_bot: Aiogram bot instance for Telegram
            discord_bot: Discord.py bot instance
            http_base_url: Base URL for HTTP API interactions
        """
        self.telegram_bot = telegram_bot
        self.discord_bot = discord_bot
        self.http_base_url = http_base_url

    async def send_reaction(
        self,
        target: PlatformTarget,
        emoji: ReactionInput,
        message_id: int,
        user_id: Union[int, None] = None,
    ) -> ReactionResult:
        """
        Send emoji reaction to a message.

        Args:
            target: Platform target information
            emoji: Emoji to react with
            message_id: Message ID to react to
            user_id: User ID (Telegram private chat fallback)

        Returns:
            ReactionResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                # Telegram message reaction

                chat_id = target.chat_id if target.chat_id != 0 else user_id
                if not chat_id:
                    return ReactionResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_ADDED,
                        error="Chat ID is required for Telegram reactions",
                    )

                await self.telegram_bot.set_message_reaction(
                    chat_id=chat_id,
                    message_id=message_id,
                    reaction=[ReactionTypeEmoji(emoji=str(emoji))],
                )

                logger.info(
                    f"Added reaction {emoji} to message {message_id} on Telegram"
                )

                return ReactionResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    emoji=str(emoji),
                    message_id=message_id,
                    action=InteractionAction.REACTION_ADDED,
                    channel_id=target.channel_id,
                )

            elif platform == PlatformType.DISCORD and self.discord_bot:
                # Discord emoji reaction
                if not target.channel_id:
                    return ReactionResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_ADDED,
                        error="Channel ID is required for Discord reactions",
                    )

                discord_channel = self.discord_bot.get_channel(target.channel_id)
                if discord_channel:
                    discord_message = await discord_channel.fetch_message(message_id)
                    await discord_message.add_reaction(str(emoji))

                    logger.info(
                        f"Added reaction {emoji} to message {message_id} on Discord"
                    )

                    return ReactionResult(
                        status=InteractionStatus.SUCCESS,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_ADDED,
                        channel_id=target.channel_id,
                    )
                else:
                    return ReactionResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_ADDED,
                        error=f"Discord channel {target.channel_id} not found",
                    )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API reaction
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/reactions"
                    payload = {
                        "platform": "http",
                        "emoji": str(emoji),
                        "message_id": message_id,
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            await response.json()
                            logger.info(f"Added reaction {emoji} via HTTP API")
                            return ReactionResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                emoji=str(emoji),
                                message_id=message_id,
                                action=InteractionAction.REACTION_ADDED,
                                channel_id=target.channel_id,
                            )
                        else:
                            error_text = await response.text()
                            return ReactionResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                emoji=str(emoji),
                                message_id=message_id,
                                action=InteractionAction.REACTION_ADDED,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return ReactionResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    emoji=str(emoji),
                    message_id=message_id,
                    action=InteractionAction.REACTION_ADDED,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(
                f"Failed to send reaction {emoji} to message {message_id}: {e}"
            )
            return ReactionResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                emoji=str(emoji),
                message_id=message_id,
                action=InteractionAction.REACTION_ADDED,
                error=f"Failed to send reaction: {e!s}",
            )

    async def remove_reaction(
        self,
        target: PlatformTarget,
        emoji: ReactionInput,
        message_id: int,
        _user_id: Union[int, None] = None,
    ) -> ReactionResult:
        """
        Remove emoji reaction from a message.

        Args:
            target: Platform target information
            emoji: Emoji to remove
            message_id: Message ID to remove reaction from
            user_id: User ID (for platform-specific handling)

        Returns:
            ReactionResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.DISCORD and self.discord_bot:
                # Discord remove reaction
                if not target.channel_id:
                    return ReactionResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_REMOVED,
                        error="Channel ID is required for Discord reaction removal",
                    )

                discord_channel = self.discord_bot.get_channel(target.channel_id)
                if discord_channel:
                    discord_message = await discord_channel.fetch_message(message_id)
                    await discord_message.remove_reaction(
                        str(emoji), self.discord_bot.user
                    )

                    logger.info(
                        f"Removed reaction {emoji} from message {message_id} on Discord"
                    )

                    return ReactionResult(
                        status=InteractionStatus.SUCCESS,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_REMOVED,
                        channel_id=target.channel_id,
                    )
                else:
                    return ReactionResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        emoji=str(emoji),
                        message_id=message_id,
                        action=InteractionAction.REACTION_REMOVED,
                        error=f"Discord channel {target.channel_id} not found",
                    )

            elif platform == PlatformType.TELEGRAM:
                # Telegram doesn't support removing specific reactions via bot API
                return ReactionResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    emoji=str(emoji),
                    message_id=message_id,
                    action=InteractionAction.REACTION_REMOVED,
                    error="Remove reaction not supported on Telegram",
                )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API could support reaction removal if implemented
                return ReactionResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    emoji=str(emoji),
                    message_id=message_id,
                    action=InteractionAction.REACTION_REMOVED,
                    error="Remove reaction not supported via HTTP API",
                )

            else:
                return ReactionResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    emoji=str(emoji),
                    message_id=message_id,
                    action=InteractionAction.REACTION_REMOVED,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(
                f"Failed to remove reaction {emoji} from message {message_id}: {e}"
            )
            return ReactionResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                emoji=str(emoji),
                message_id=message_id,
                action=InteractionAction.REACTION_REMOVED,
                error=f"Failed to remove reaction: {e!s}",
            )

    async def create_poll(
        self,
        target: PlatformTarget,
        poll_options: PollOptions,
    ) -> PollResult:
        """
        Create a poll with multiple options.

        Args:
            target: Platform target information
            poll_options: Poll configuration including question and options

        Returns:
            PollResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                # Telegram poll
                message = await self.telegram_bot.send_poll(
                    chat_id=target.chat_id,
                    question=poll_options.question,
                    options=poll_options.options,
                    is_anonymous=poll_options.is_anonymous,
                    allows_multiple_answers=poll_options.multiple_answers,
                    open_period=poll_options.open_period,
                )

                logger.info(f"Created poll '{poll_options.question}' on Telegram")

                return PollResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    poll_id=message.poll.id,
                    message_id=message.message_id,
                    question=poll_options.question,
                    options=poll_options.options,
                    channel_id=target.channel_id,
                )

            elif platform == PlatformType.DISCORD and self.discord_bot:
                # Discord doesn't have native polls, use embed with reactions
                if not target.channel_id:
                    return PollResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        poll_id=None,
                        message_id=None,
                        question=poll_options.question,
                        options=poll_options.options,
                        error="Channel ID is required for Discord polls",
                    )

                # Import discord here to avoid dependency issues
                try:
                    import discord
                except ImportError:
                    return PollResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        poll_id=None,
                        message_id=None,
                        question=poll_options.question,
                        options=poll_options.options,
                        error="Discord.py not installed",
                    )

                embed = discord.Embed(
                    title=f"📊 {poll_options.question}",
                    description="\n".join(
                        f"{chr(0x1F1E6 + i)} {option}"
                        for i, option in enumerate(poll_options.options)
                    ),
                    color=discord.Color.blue(),
                )
                embed.set_footer(text="React with the emoji to vote!")

                channel = self.discord_bot.get_channel(target.channel_id)
                if channel:
                    message = await channel.send(embed=embed)

                    # Add reaction emojis (A, B, C, D, etc.)
                    for i in range(len(poll_options.options)):
                        if i < 26:  # Limit to alphabet letters
                            await message.add_reaction(chr(0x1F1E6 + i))

                    logger.info(f"Created poll '{poll_options.question}' on Discord")

                    return PollResult(
                        status=InteractionStatus.SUCCESS,
                        platform=platform,
                        poll_id=None,  # Discord doesn't provide poll IDs
                        message_id=message.id,
                        question=poll_options.question,
                        options=poll_options.options,
                        channel_id=target.channel_id,
                    )
                else:
                    return PollResult(
                        status=InteractionStatus.ERROR,
                        platform=platform,
                        poll_id=None,
                        message_id=None,
                        question=poll_options.question,
                        options=poll_options.options,
                        error=f"Discord channel {target.channel_id} not found",
                    )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API poll creation
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/polls"
                    payload = {
                        "question": poll_options.question,
                        "options": poll_options.options,
                        "is_anonymous": poll_options.is_anonymous,
                        "multiple_answers": poll_options.multiple_answers,
                        "open_period": poll_options.open_period,
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            response_data = await response.json()
                            logger.info(
                                f"Created poll '{poll_options.question}' via HTTP API"
                            )
                            return PollResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                poll_id=response_data.get("poll_id"),
                                message_id=response_data.get("message_id"),
                                question=poll_options.question,
                                options=poll_options.options,
                                channel_id=target.channel_id,
                            )
                        else:
                            error_text = await response.text()
                            return PollResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                poll_id=None,
                                message_id=None,
                                question=poll_options.question,
                                options=poll_options.options,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return PollResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    poll_id=None,
                    message_id=None,
                    question=poll_options.question,
                    options=poll_options.options,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(f"Failed to create poll '{poll_options.question}': {e}")
            return PollResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                poll_id=None,
                message_id=None,
                question=poll_options.question,
                options=poll_options.options,
                error=f"Failed to create poll: {e!s}",
            )

    async def create_quiz(
        self,
        target: PlatformTarget,
        quiz_options: QuizOptions,
    ) -> QuizResult:
        """
        Create a quiz with a correct answer.

        Args:
            target: Platform target information
            quiz_options: Quiz configuration including question, options, and correct answer

        Returns:
            QuizResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                # Telegram quiz
                message = await self.telegram_bot.send_poll(
                    chat_id=target.chat_id,
                    question=quiz_options.question,
                    options=quiz_options.options,
                    type="quiz",
                    correct_option_id=quiz_options.correct_option,
                    explanation=quiz_options.explanation,
                    open_period=quiz_options.open_period,
                )

                logger.info(f"Created quiz '{quiz_options.question}' on Telegram")

                return QuizResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    quiz_id=message.poll.id,
                    message_id=message.message_id,
                    question=quiz_options.question,
                    options=quiz_options.options,
                    correct_option=quiz_options.correct_option,
                )

            elif platform == PlatformType.DISCORD:
                # Discord quiz would need custom implementation with buttons
                return QuizResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    quiz_id=None,
                    message_id=None,
                    question=quiz_options.question,
                    options=quiz_options.options,
                    correct_option=quiz_options.correct_option,
                    error="Quiz creation not supported on Discord (requires custom button implementation)",
                )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API quiz creation
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/quizzes"
                    payload = {
                        "question": quiz_options.question,
                        "options": quiz_options.options,
                        "correct_option": quiz_options.correct_option,
                        "explanation": quiz_options.explanation,
                        "open_period": quiz_options.open_period,
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            response_data = await response.json()
                            logger.info(
                                f"Created quiz '{quiz_options.question}' via HTTP API"
                            )
                            return QuizResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                quiz_id=response_data.get("quiz_id"),
                                message_id=response_data.get("message_id"),
                                question=quiz_options.question,
                                options=quiz_options.options,
                                correct_option=quiz_options.correct_option,
                            )
                        else:
                            error_text = await response.text()
                            return QuizResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                quiz_id=None,
                                message_id=None,
                                question=quiz_options.question,
                                options=quiz_options.options,
                                correct_option=quiz_options.correct_option,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return QuizResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    quiz_id=None,
                    message_id=None,
                    question=quiz_options.question,
                    options=quiz_options.options,
                    correct_option=quiz_options.correct_option,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(f"Failed to create quiz '{quiz_options.question}': {e}")
            return QuizResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                quiz_id=None,
                message_id=None,
                question=quiz_options.question,
                options=quiz_options.options,
                correct_option=quiz_options.correct_option,
                error=f"Failed to create quiz: {e!s}",
            )

    async def pin_message(
        self,
        target: PlatformTarget,
        message_id: int,
        disable_notification: bool = False,
    ) -> MessageActionResult:
        """
        Pin a message in the chat.

        Args:
            target: Platform target information
            message_id: Message ID to pin
            disable_notification: Whether to notify about pinning

        Returns:
            MessageActionResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                await self.telegram_bot.pin_message(
                    chat_id=target.chat_id,
                    message_id=message_id,
                    disable_notification=disable_notification,
                )

                logger.info(f"Pinned message {message_id} on Telegram")

                return MessageActionResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    action=InteractionAction.MESSAGE_PINNED,
                    message_id=message_id,
                )

            elif platform == PlatformType.DISCORD:
                # Discord doesn't have message pinning in the same way
                # Could use channel announcements or embeds instead
                return MessageActionResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_PINNED,
                    message_id=message_id,
                    error="Message pinning not available on Discord (different system)",
                )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API pinning
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/messages/{message_id}/pin"
                    payload = {
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                        "disable_notification": disable_notification,
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            logger.info(f"Pinned message {message_id} via HTTP API")
                            return MessageActionResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                action=InteractionAction.MESSAGE_PINNED,
                                message_id=message_id,
                            )
                        else:
                            error_text = await response.text()
                            return MessageActionResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                action=InteractionAction.MESSAGE_PINNED,
                                message_id=message_id,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return MessageActionResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_PINNED,
                    message_id=message_id,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(f"Failed to pin message {message_id}: {e}")
            return MessageActionResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                action=InteractionAction.MESSAGE_PINNED,
                message_id=message_id,
                error=f"Failed to pin message: {e!s}",
            )

    async def forward_message(
        self,
        target: PlatformTarget,
        from_chat_id: int,
        message_id: int,
        disable_notification: bool = False,
    ) -> MessageActionResult:
        """
        Forward a message to another chat.

        Args:
            target: Platform target information
            from_chat_id: Source chat ID
            message_id: Message ID to forward
            disable_notification: Whether to notify about forwarding

        Returns:
            MessageActionResult with operation status and details
        """
        platform = target.platform

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                message = await self.telegram_bot.forward_message(
                    chat_id=target.chat_id,
                    from_chat_id=from_chat_id,
                    message_id=message_id,
                    disable_notification=disable_notification,
                )

                logger.info(
                    f"Forwarded message {message_id} from chat {from_chat_id} to {target.chat_id}"
                )

                return MessageActionResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    action=InteractionAction.MESSAGE_FORWARDED,
                    message_id=message_id,
                    new_message_id=message.message_id,
                    original_message_id=message_id,
                    from_chat_id=from_chat_id,
                )

            elif platform == PlatformType.DISCORD:
                # Discord message forwarding would need webhooks or copying
                return MessageActionResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_FORWARDED,
                    message_id=message_id,
                    from_chat_id=from_chat_id,
                    error="Message forwarding not supported on Discord (requires webhooks or copying)",
                )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API forwarding
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/messages/forward"
                    payload = {
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                        "from_chat_id": from_chat_id,
                        "message_id": message_id,
                        "disable_notification": disable_notification,
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            response_data = await response.json()
                            logger.info(f"Forwarded message {message_id} via HTTP API")
                            return MessageActionResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                action=InteractionAction.MESSAGE_FORWARDED,
                                message_id=message_id,
                                new_message_id=response_data.get("new_message_id"),
                                original_message_id=message_id,
                                from_chat_id=from_chat_id,
                            )
                        else:
                            error_text = await response.text()
                            return MessageActionResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                action=InteractionAction.MESSAGE_FORWARDED,
                                message_id=message_id,
                                from_chat_id=from_chat_id,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return MessageActionResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_FORWARDED,
                    message_id=message_id,
                    from_chat_id=from_chat_id,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(f"Failed to forward message {message_id}: {e}")
            return MessageActionResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                action=InteractionAction.MESSAGE_FORWARDED,
                message_id=message_id,
                from_chat_id=from_chat_id,
                error=f"Failed to forward message: {e!s}",
            )

    async def copy_message(
        self,
        target: PlatformTarget,
        from_chat_id: int,
        message_id: int,
        copy_options: Union[MessageCopyOptions, None] = None,
    ) -> MessageActionResult:
        """
        Copy a message to another chat (without forward header).

        Args:
            target: Platform target information
            from_chat_id: Source chat ID
            message_id: Message ID to copy
            copy_options: Options for message copying (caption, parse mode, etc.)

        Returns:
            MessageActionResult with operation status and details
        """
        platform = target.platform

        # Use default copy options if not provided
        if copy_options is None:
            copy_options = MessageCopyOptions()

        try:
            if platform == PlatformType.TELEGRAM and self.telegram_bot:
                message = await self.telegram_bot.copy_message(
                    chat_id=target.chat_id,
                    from_chat_id=from_chat_id,
                    message_id=message_id,
                    caption=copy_options.caption,
                    parse_mode=copy_options.parse_mode.value,
                    disable_notification=copy_options.disable_notification,
                )

                logger.info(
                    f"Copied message {message_id} from chat {from_chat_id} to {target.chat_id}"
                )

                return MessageActionResult(
                    status=InteractionStatus.SUCCESS,
                    platform=platform,
                    action=InteractionAction.MESSAGE_COPIED,
                    message_id=message_id,
                    new_message_id=message.message_id,
                    original_message_id=message_id,
                    from_chat_id=from_chat_id,
                )

            elif platform == PlatformType.DISCORD:
                # Discord message copying would need webhooks or manual recreation
                return MessageActionResult(
                    status=InteractionStatus.NOT_SUPPORTED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_COPIED,
                    message_id=message_id,
                    from_chat_id=from_chat_id,
                    error="Message copying not supported on Discord (requires webhooks or manual recreation)",
                )

            elif platform == PlatformType.HTTP and self.http_base_url:
                # HTTP API copying
                async with ClientSession() as http_session:
                    url = f"{self.http_base_url}/api/messages/copy"
                    payload = {
                        "target": {
                            "chat_id": target.chat_id,
                            "channel_id": target.channel_id,
                        },
                        "from_chat_id": from_chat_id,
                        "message_id": message_id,
                        "caption": copy_options.caption,
                        "parse_mode": copy_options.parse_mode.value,
                        "disable_notification": copy_options.disable_notification,
                    }
                    async with http_session.post(url, json=payload) as response:
                        if response.status == 200:
                            response_data = await response.json()
                            logger.info(f"Copied message {message_id} via HTTP API")
                            return MessageActionResult(
                                status=InteractionStatus.SUCCESS,
                                platform=platform,
                                action=InteractionAction.MESSAGE_COPIED,
                                message_id=message_id,
                                new_message_id=response_data.get("new_message_id"),
                                original_message_id=message_id,
                                from_chat_id=from_chat_id,
                            )
                        else:
                            error_text = await response.text()
                            return MessageActionResult(
                                status=InteractionStatus.ERROR,
                                platform=platform,
                                action=InteractionAction.MESSAGE_COPIED,
                                message_id=message_id,
                                from_chat_id=from_chat_id,
                                error=f"HTTP API error: {response.status} - {error_text}",
                            )

            else:
                return MessageActionResult(
                    status=InteractionStatus.NOT_CONFIGURED,
                    platform=platform,
                    action=InteractionAction.MESSAGE_COPIED,
                    message_id=message_id,
                    from_chat_id=from_chat_id,
                    error=f"Platform {platform.value} not supported or not configured",
                )

        except Exception as e:
            logger.error(f"Failed to copy message {message_id}: {e}")
            return MessageActionResult(
                status=InteractionStatus.ERROR,
                platform=platform,
                action=InteractionAction.MESSAGE_COPIED,
                message_id=message_id,
                from_chat_id=from_chat_id,
                error=f"Failed to copy message: {e!s}",
            )

    async def get_user_interactions(
        self,
        target: PlatformTarget,
        user_id: int,
        _limit: int = 10,
        _offset: int = 0,
    ) -> InteractionResult:
        """
        Get interaction history for a user.

        Args:
            target: Platform target information
            user_id: User ID to get interactions for
            limit: Maximum number of interactions to return
            offset: Offset for pagination

        Returns:
            InteractionResult with interaction history data
        """
        try:
            # This would require database storage of interactions
            # For now, return a placeholder response
            logger.info(
                f"Getting interactions for user {user_id} on {target.platform.value}"
            )

            return InteractionResult(
                status=InteractionStatus.SUCCESS,
                platform=target.platform,
                message=f"Interaction history for user {user_id} not implemented yet",
            )

        except Exception as e:
            logger.error(f"Failed to get interactions for user {user_id}: {e}")
            return InteractionResult(
                status=InteractionStatus.ERROR,
                platform=target.platform,
                error=f"Failed to get interactions: {e!s}",
            )

    async def get_platform_features(
        self, platform: PlatformInput
    ) -> dict[str, Union[PlatformFeatures, str]]:
        """
        Get available features for a specific platform.

        Args:
            platform: Platform type or name

        Returns:
            Dictionary with platform features information
        """
        # Convert string to PlatformType if needed
        if isinstance(platform, str):
            try:
                platform_type = PlatformType(platform.lower())
            except ValueError:
                return {
                    "success": False,
                    "error": f"Unknown platform: {platform}",
                }
        else:
            platform_type = platform

        # Define platform features
        features_map = {
            PlatformType.TELEGRAM: PlatformFeatures(
                reactions=True,
                polls=True,
                quizzes=True,
                pinning=True,
                forwarding=True,
                copying=True,
                anonymous_polls=True,
                multiple_answers=True,
                quiz_explanations=True,
            ),
            PlatformType.DISCORD: PlatformFeatures(
                reactions=True,
                polls=True,  # Via embed + reactions
                quizzes=False,  # Would need custom implementation
                pinning=False,  # Different system
                forwarding=False,  # Via webhooks
                copying=False,
                anonymous_polls=False,
                multiple_answers=True,
                rich_embeds=True,
                components=True,
                modals=True,
            ),
            PlatformType.HTTP: PlatformFeatures(
                reactions=True,  # If implemented in API
                polls=True,  # If implemented in API
                quizzes=True,  # If implemented in API
                pinning=True,  # If implemented in API
                forwarding=True,  # If implemented in API
                copying=True,  # If implemented in API
                webhook_support=True,
                api_integration=True,
            ),
        }

        features = features_map.get(platform_type)
        if not features:
            return {
                "success": False,
                "error": f"No features defined for platform: {platform_type.value}",
            }

        logger.info(f"Retrieved features for platform {platform_type.value}")

        return {
            "success": True,
            "platform": platform_type.value,
            "features": features.to_dict(),
        }


# Global instance for backward compatibility
interaction_tool: Union[InteractionTool, None] = None


def get_interaction_tool() -> InteractionTool:
    """
    Get or create global interaction tool instance.

    Returns:
        Global InteractionTool instance
    """
    global interaction_tool
    if interaction_tool is None:
        interaction_tool = InteractionTool()
        logger.info("Created global interaction tool instance")
    return interaction_tool


async def get_interaction_tool_with_session() -> InteractionTool:
    """
    Get interaction tool with fresh database session.

    Returns:
        InteractionTool instance with fresh database session
    """

    async with get_db_session() as session:
        tool = InteractionTool(session=session)
        logger.info("Created interaction tool with fresh database session")
        return tool
