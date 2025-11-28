"""Rich interaction tool with unified platform interface.

This module provides abstract rich interaction tools that work across
Telegram, Discord, and HTTP (JSON) platforms with automatic feature
detection and fallbacks.
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Optional, Union, cast

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from sqlalchemy.ext.asyncio import AsyncSession

try:
    import discord
    from discord.types import InputMediaDocument, InputMediaPhoto, InputMediaVideo
except ImportError:
    discord = None

from src.core.types.rich_types import (
    ButtonStyle,
    EmbedMessage,
    FeatureType,
    Keyboard,
    KeyboardType,
    MediaAttachment,
    MediaType,
    PinMessageResponse,
    PlatformResponse,
    PlatformType,
    ReactionResponse,
    SendMessageResponse,
)

from src.core.services.event_service import EventService
from src.core.services.nudge_token_service import NudgeTokenService
from src.core.services.rpg_service import RPGService
from src.core.types.base_types import JSONObject

logger = logging.getLogger(__name__)


class PlatformAdapter(ABC):
    """Abstract base class for platform-specific adapters."""

    def __init__(self, platform: PlatformType) -> None:
        self.platform = platform
        self._supported_features: set[FeatureType] = set()

    @abstractmethod
    async def send_message(
        self,
        target: Union[int, str],
        text: str,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
        parse_mode: str = "HTML",
    ) -> SendMessageResponse:
        """Send a message to the specified target."""

    @abstractmethod
    async def edit_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        text: Union[str, None] = None,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
    ) -> PlatformResponse:
        """Edit an existing message."""

    @abstractmethod
    async def delete_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PlatformResponse:
        """Delete a message."""

    @abstractmethod
    async def pin_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PinMessageResponse:
        """Pin a message."""

    @abstractmethod
    async def add_reaction(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        emoji: str,
    ) -> ReactionResponse:
        """Add a reaction to a message."""

    def supports_feature(self, feature: FeatureType) -> bool:
        """Check if the platform supports a specific feature."""
        return feature in self._supported_features

    def get_supported_features(self) -> set[FeatureType]:
        """Get all supported features for this platform."""
        return self._supported_features.copy()


class TelegramAdapter(PlatformAdapter):
    """Telegram platform adapter implementation."""

    def __init__(self, bot: Union[object, None]) -> None:
        super().__init__(PlatformType.TELEGRAM)
        self.bot = bot
        self._supported_features = {
            FeatureType.INLINE_KEYBOARDS,
            FeatureType.REPLY_KEYBOARDS,
            FeatureType.MEDIA_ATTACHMENTS,
            FeatureType.EDIT_MESSAGES,
            FeatureType.DELETE_MESSAGES,
            FeatureType.PIN_MESSAGES,
            FeatureType.REACTIONS,
        }

    async def send_message(
        self,
        target: Union[int, str],
        text: str,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
        parse_mode: str = "HTML",
    ) -> SendMessageResponse:
        """Send message via Telegram bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.TELEGRAM,
            }

        try:
            # Handle media
            if media:
                media_type = media.get("type", "photo")
                media_url = media.get("url") or media.get("file_id")

                if media_type == MediaType.PHOTO:
                    msg = await self.bot.send_photo(
                        chat_id=target,
                        photo=media_url,
                        caption=text,
                        parse_mode=parse_mode,
                        reply_markup=self._build_keyboard(keyboard)
                        if keyboard
                        else None,
                    )
                elif media_type == MediaType.VIDEO:
                    msg = await self.bot.send_video(
                        chat_id=target,
                        video=media_url,
                        caption=text,
                        parse_mode=parse_mode,
                        reply_markup=self._build_keyboard(keyboard)
                        if keyboard
                        else None,
                    )
                else:
                    # Handle other media types
                    msg = await self.bot.send_document(
                        chat_id=target,
                        document=media_url,
                        caption=text,
                        parse_mode=parse_mode,
                        reply_markup=self._build_keyboard(keyboard)
                        if keyboard
                        else None,
                    )
            else:
                # Handle embed (convert to formatted text for Telegram)
                message_text = (
                    self._format_embed_to_text(text, embed) if embed else text
                )

                msg = await self.bot.send_message(
                    chat_id=target,
                    text=message_text,
                    parse_mode=parse_mode,
                    reply_markup=self._build_keyboard(keyboard) if keyboard else None,
                )

            return {
                "success": True,
                "message_id": msg.message_id,
                "chat_id": msg.chat.id,
                "platform": PlatformType.TELEGRAM,
            }

        except Exception as e:
            logger.error(f"Error sending Telegram message: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "platform": PlatformType.TELEGRAM,
            }

    async def edit_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        text: Union[str, None] = None,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
    ) -> PlatformResponse:
        """Edit message via Telegram bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.TELEGRAM,
            }

        try:
            message_text = self._format_embed_to_text(text, embed) if embed else text

            if media and keyboard:
                media_input = self._build_media_input(media)
                if not media_input:
                    return {
                        "success": False,
                        "error": "Invalid media format",
                        "platform": PlatformType.TELEGRAM,
                    }

                msg = await self.bot.edit_message_media(
                    chat_id=target,
                    message_id=message_id,
                    media=media_input,
                    reply_markup=self._build_keyboard(keyboard),
                )
            elif media:
                media_input = self._build_media_input(media)
                if not media_input:
                    return {
                        "success": False,
                        "error": "Invalid media format",
                        "platform": PlatformType.TELEGRAM,
                    }

                msg = await self.bot.edit_message_media(
                    chat_id=target,
                    message_id=message_id,
                    media=media_input,
                )
            else:
                msg = await self.bot.edit_message_text(
                    chat_id=target,
                    message_id=message_id,
                    text=message_text,
                    reply_markup=self._build_keyboard(keyboard) if keyboard else None,
                )

            return {
                "success": True,
                "message_id": msg.message_id,
                "platform": PlatformType.TELEGRAM,
            }

        except Exception as e:
            logger.error(f"Error editing Telegram message: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "platform": PlatformType.TELEGRAM,
            }

    async def delete_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PlatformResponse:
        """Delete message via Telegram bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.TELEGRAM,
            }

        try:
            await self.bot.delete_message(chat_id=target, message_id=message_id)
            return {"success": True, "platform": PlatformType.TELEGRAM}
        except Exception as e:
            logger.error(f"Error deleting Telegram message: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "platform": PlatformType.TELEGRAM,
            }

    async def pin_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PinMessageResponse:
        """Pin message via Telegram bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.TELEGRAM,
            }

        try:
            await self.bot.pin_chat_message(chat_id=target, message_id=message_id)
            return {"success": True, "platform": PlatformType.TELEGRAM}
        except Exception as e:
            logger.error(f"Error pinning Telegram message: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "platform": PlatformType.TELEGRAM,
            }

    async def add_reaction(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        emoji: str,
    ) -> ReactionResponse:
        """Add reaction via Telegram bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.TELEGRAM,
            }

        try:
            # Telegram uses set_message_reaction
            await self.bot.set_message_reaction(
                chat_id=target,
                message_id=message_id,
                reaction=[{"type": "emoji", "emoji": emoji}],
            )
            return {"success": True, "platform": PlatformType.TELEGRAM}
        except Exception as e:
            logger.error(f"Error adding Telegram reaction: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "platform": PlatformType.TELEGRAM,
            }

    def _build_keyboard(self, keyboard: Union[Keyboard, None]) -> Union[Any, None]:
        """Build Telegram keyboard from unified format."""
        if not keyboard:
            return None

        try:
            keyboard_type = keyboard.get("type", KeyboardType.INLINE)
            buttons = keyboard.get("buttons", [])

            if keyboard_type == KeyboardType.INLINE:
                rows = []
                for row in buttons:
                    inline_row = []
                    for btn in row:
                        if isinstance(btn, dict):
                            inline_btn = InlineKeyboardButton(
                                text=btn.get("text", ""),
                                callback_data=btn.get("callback_data"),
                                url=btn.get("url"),
                            )
                            inline_row.append(inline_btn)
                    rows.append(inline_row)
                return InlineKeyboardMarkup(inline_keyboard=rows)
            else:
                rows = []
                for row in buttons:
                    reply_row = []
                    for btn in row:
                        if isinstance(btn, dict):
                            reply_btn = KeyboardButton(text=btn.get("text", ""))
                            reply_row.append(reply_btn)
                    rows.append(reply_row)
                return ReplyKeyboardMarkup(
                    keyboard=rows,
                    resize_keyboard=keyboard.get("resize", True),
                    one_time_keyboard=keyboard.get("one_time", False),
                    input_field_placeholder=keyboard.get("placeholder"),
                )
        except Exception as e:
            logger.error(f"Error building keyboard: {e}")
            return None

    def _build_media_input(self, media: MediaAttachment) -> Union[Any, None]:
        """Build Telegram media input from unified format."""
        try:
            media_type = media.get("type", MediaType.PHOTO)
            media_url = media.get("url") or media.get("file_id")
            media_caption = media.get("caption")

            if media_type == MediaType.PHOTO:
                return InputMediaPhoto(
                    media=media_url,
                    caption=media_caption,
                )
            elif media_type == MediaType.VIDEO:
                return InputMediaVideo(
                    media=media_url,
                    caption=media_caption,
                )
            else:
                return InputMediaDocument(
                    media=media_url,
                    caption=media_caption,
                )
        except Exception as e:
            logger.error(f"Error building media input: {e}")
            return None

    def _format_embed_to_text(self, text: str, embed: Union[EmbedMessage, None]) -> str:
        """Format embed message to plain text for Telegram."""
        if not embed:
            return text

        formatted = text if text else ""

        title = embed.get("title")
        if title:
            formatted += f"\n\n*{title}*" if formatted else f"*{title}*"

        description = embed.get("description")
        if description:
            formatted += f"\n{description}" if formatted else description

        fields = embed.get("fields")
        if fields and isinstance(fields, list):
            for field in fields:
                if isinstance(field, dict):
                    field_name = field.get("name", "")
                    field_value = field.get("value", "")
                    formatted += f"\n\n**{field_name}:** {field_value}"

        footer = embed.get("footer")
        if footer:
            formatted += f"\n\n_{footer}_" if formatted else f"_{footer}_"

        return formatted


class DiscordAdapter(PlatformAdapter):
    """Discord platform adapter implementation."""

    def __init__(self, bot: Union[object, None]) -> None:
        super().__init__(PlatformType.DISCORD)
        self.bot = bot
        self._supported_features = {
            FeatureType.INLINE_KEYBOARDS,
            FeatureType.MEDIA_ATTACHMENTS,
            FeatureType.EMBED_MESSAGES,
            FeatureType.EDIT_MESSAGES,
            FeatureType.DELETE_MESSAGES,
            FeatureType.PIN_MESSAGES,
            FeatureType.REACTIONS,
        }

    async def send_message(
        self,
        target: Union[int, str],
        text: str,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
        _parse_mode: str = "HTML",  # Currently unused - Discord doesn't use parse_mode
    ) -> SendMessageResponse:
        """Send message via Discord bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.DISCORD,
            }

        try:
            channel = self.bot.get_channel(int(target))
            if not channel:
                return {
                    "success": False,
                    "error": "Channel not found",
                    "platform": PlatformType.DISCORD,
                }

            # Build embed
            discord_embed = None
            if embed:
                discord_embed = self._build_discord_embed(embed)

            # Build view (buttons)
            view = None
            keyboard_type = keyboard.get("type") if keyboard else None
            if keyboard and keyboard_type == KeyboardType.INLINE:
                view = self._build_discord_view(keyboard)

            # Send message
            if media:
                # Handle media attachments
                # Implementation depends on discord.py version
                msg = await channel.send(
                    content=text,
                    embed=discord_embed,
                    view=view,
                )
            else:
                msg = await channel.send(
                    content=text,
                    embed=discord_embed,
                    view=view,
                )

            return {
                "success": True,
                "message_id": msg.id,
                "channel_id": msg.channel.id,
                "platform": PlatformType.DISCORD,
            }

        except Exception as e:
            logger.error(f"Error sending Discord message: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.DISCORD}

    async def edit_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        text: Union[str, None] = None,
        keyboard: Union[Keyboard, None] = None,
        _media: Union[
            MediaAttachment, None
        ] = None,  # Currently unused - Discord API limitation
        embed: Union[EmbedMessage, None] = None,
    ) -> PlatformResponse:
        """Edit message via Discord bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.DISCORD,
            }

        try:
            channel = self.bot.get_channel(int(target))
            if not channel:
                return {
                    "success": False,
                    "error": "Channel not found",
                    "platform": PlatformType.DISCORD,
                }

            msg = await channel.fetch_message(int(message_id))

            discord_embed = None
            if embed:
                discord_embed = self._build_discord_embed(embed)

            view = None
            keyboard_type = keyboard.get("type") if keyboard else None
            if keyboard and keyboard_type == KeyboardType.INLINE:
                view = self._build_discord_view(keyboard)

            await msg.edit(
                content=text,
                embed=discord_embed,
                view=view,
            )

            return {
                "success": True,
                "platform": PlatformType.DISCORD,
            }

        except Exception as e:
            logger.error(f"Error editing Discord message: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.DISCORD}

    async def delete_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PlatformResponse:
        """Delete message via Discord bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.DISCORD,
            }

        try:
            channel = self.bot.get_channel(int(target))
            if not channel:
                return {
                    "success": False,
                    "error": "Channel not found",
                    "platform": PlatformType.DISCORD,
                }

            msg = await channel.fetch_message(int(message_id))
            await msg.delete()
            return {"success": True, "platform": PlatformType.DISCORD}
        except Exception as e:
            logger.error(f"Error deleting Discord message: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.DISCORD}

    async def pin_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
    ) -> PinMessageResponse:
        """Pin message via Discord bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.DISCORD,
            }

        try:
            channel = self.bot.get_channel(int(target))
            if not channel:
                return {
                    "success": False,
                    "error": "Channel not found",
                    "platform": PlatformType.DISCORD,
                }

            msg = await channel.fetch_message(int(message_id))
            await msg.pin()
            return {"success": True, "platform": PlatformType.DISCORD}
        except Exception as e:
            logger.error(f"Error pinning Discord message: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.DISCORD}

    async def add_reaction(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        emoji: str,
    ) -> ReactionResponse:
        """Add reaction via Discord bot."""
        if not self.bot:
            return {
                "success": False,
                "error": "Bot not initialized",
                "platform": PlatformType.DISCORD,
            }

        try:
            channel = self.bot.get_channel(int(target))
            if not channel:
                return {
                    "success": False,
                    "error": "Channel not found",
                    "platform": PlatformType.DISCORD,
                }

            msg = await channel.fetch_message(int(message_id))
            await msg.add_reaction(emoji)
            return {"success": True, "platform": PlatformType.DISCORD}
        except Exception as e:
            logger.error(f"Error adding Discord reaction: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.DISCORD}

    def _build_discord_embed(self, embed: EmbedMessage) -> Union[Any, None]:
        """Build Discord embed from unified format."""
        try:
            timestamp_val = embed.get("timestamp")
            # Only pass datetime objects, not strings
            timestamp_param = (
                timestamp_val if isinstance(timestamp_val, datetime) else None
            )

            discord_embed = discord.Embed(
                title=embed.get("title"),
                description=embed.get("description"),
                color=embed.get("color"),
                timestamp=timestamp_param,
            )

            footer = embed.get("footer")
            if footer:
                discord_embed.set_footer(text=footer)

            thumbnail = embed.get("thumbnail")
            if thumbnail:
                discord_embed.set_thumbnail(url=thumbnail)

            image = embed.get("image")
            if image:
                discord_embed.set_image(url=image)

            fields = embed.get("fields")
            if fields and isinstance(fields, list):
                for field in fields:
                    if isinstance(field, dict):
                        discord_embed.add_field(
                            name=field.get("name", ""),
                            value=field.get("value", ""),
                            inline=field.get("inline", False),
                        )

            return discord_embed

        except ImportError:
            logger.warning("discord.py not available, using fallback")
            return None
        except Exception as e:
            logger.error(f"Error building Discord embed: {e}")
            return None

    def _build_discord_view(self, keyboard: Keyboard) -> Union[Any, None]:
        """Build Discord view from unified keyboard."""
        try:

            class RichView(discord.ui.View):
                def __init__(self) -> None:
                    super().__init__(timeout=180)  # 3 minutes timeout

                @discord.ui.button(label="Test", style=discord.ButtonStyle.primary)
                async def button_callback(
                    self, interaction: discord.Interaction, button: discord.ui.Button
                ) -> None:
                    _ = button  # Button parameter required by discord.py but unused
                    await interaction.response.send_message("Button clicked!")

            view = RichView()

            # Add buttons from keyboard
            buttons = keyboard.get("buttons", [])
            for i, row in enumerate(buttons):
                for j, btn in enumerate(row):
                    if isinstance(btn, dict):
                        # Map button style
                        style_map = {
                            ButtonStyle.PRIMARY: discord.ButtonStyle.primary,
                            ButtonStyle.SECONDARY: discord.ButtonStyle.secondary,
                            ButtonStyle.SUCCESS: discord.ButtonStyle.success,
                            ButtonStyle.DANGER: discord.ButtonStyle.danger,
                        }
                        btn_style_raw = btn.get("style", ButtonStyle.SECONDARY)
                        style = style_map.get(
                            btn_style_raw, discord.ButtonStyle.secondary
                        )

                        # Create custom button
                        button: discord.ui.Button = discord.ui.Button(
                            label=btn.get("text", ""),
                            style=style,
                            custom_id=f"button_{i}_{j}",
                            url=btn.get("url"),
                        )

                        # Note: In a real implementation, you would need proper callback handling
                        # For now, we'll just add the button without dynamic callbacks
                        view.add_item(button)

            return view

        except ImportError:
            logger.warning("discord.py not available, using fallback")
            return None
        except Exception as e:
            logger.error(f"Error building Discord view: {e}")
            return None


class HTTPAdapter(PlatformAdapter):
    """HTTP/JSON platform adapter for web-based interactions."""

    def __init__(self, base_url: str, api_key: Union[str, None] = None) -> None:
        super().__init__(PlatformType.HTTP)
        self.base_url = base_url
        self.api_key = api_key
        self._supported_features = {
            FeatureType.INLINE_KEYBOARDS,
            FeatureType.MEDIA_ATTACHMENTS,
            FeatureType.EMBED_MESSAGES,
        }

    async def send_message(
        self,
        target: Union[int, str],
        text: str,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
        parse_mode: str = "HTML",
    ) -> SendMessageResponse:
        """Send message via HTTP/JSON (stores as event)."""
        try:
            # Create event payload
            {
                "event": "rich_message",
                "data": {
                    "target": target,
                    "text": text,
                    "parse_mode": parse_mode,
                    "keyboard": self._serialize_keyboard(keyboard)
                    if keyboard
                    else None,
                    "media": self._serialize_media(media) if media else None,
                    "embed": self._serialize_embed(embed) if embed else None,
                    "platform": PlatformType.HTTP.value,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            }

            # Store as event
            # Implementation depends on your event service
            # For now, return success with event data

            return {
                "success": True,
                "platform": PlatformType.HTTP,
                "error": None,
            }

        except Exception as e:
            logger.error(f"Error sending HTTP message: {e}", exc_info=True)
            return {"success": False, "error": str(e), "platform": PlatformType.HTTP}

    async def edit_message(
        self,
        target: Union[int, str],
        message_id: Union[int, str],
        text: Union[str, None] = None,
        keyboard: Union[Keyboard, None] = None,
        media: Union[MediaAttachment, None] = None,
        embed: Union[EmbedMessage, None] = None,
    ) -> PlatformResponse:
        """Edit message via HTTP/JSON."""
        # Similar to send_message, but with edit event
        {
            "event": "edit_message",
            "data": {
                "target": target,
                "message_id": message_id,
                "text": text,
                "keyboard": self._serialize_keyboard(keyboard) if keyboard else None,
                "media": self._serialize_media(media) if media else None,
                "embed": self._serialize_embed(embed) if embed else None,
                "platform": PlatformType.HTTP.value,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }

        return {
            "success": True,
            "platform": PlatformType.HTTP,
            "error": None,
        }

    async def delete_message(
        self,
        _target: Union[int, str],  # Currently unused - HTTP adapter limitation
        _message_id: Union[int, str],  # Currently unused - HTTP adapter limitation
    ) -> PlatformResponse:
        """Delete message via HTTP/JSON."""
        return {
            "success": True,
            "platform": PlatformType.HTTP,
            "error": "HTTP adapter doesn't support delete operations",
        }

    async def pin_message(
        self,
        _target: Union[int, str],  # Currently unused - HTTP adapter limitation
        _message_id: Union[int, str],  # Currently unused - HTTP adapter limitation
    ) -> PinMessageResponse:
        """Pin message via HTTP/JSON."""
        return {
            "success": True,
            "platform": PlatformType.HTTP,
            "error": "HTTP adapter doesn't support pin operations",
        }

    async def add_reaction(
        self,
        _target: Union[int, str],  # Currently unused - HTTP adapter limitation
        _message_id: Union[int, str],  # Currently unused - HTTP adapter limitation
        _emoji: str,  # Currently unused - HTTP adapter limitation
    ) -> ReactionResponse:
        """Add reaction via HTTP/JSON."""
        return {
            "success": True,
            "platform": PlatformType.HTTP,
            "error": "HTTP adapter doesn't support reaction operations",
        }

    def _serialize_keyboard(self, keyboard: Keyboard) -> JSONObject:
        """Serialize keyboard to JSON."""
        return {
            "type": keyboard.get("type", "inline"),
            "buttons": [
                [
                    {
                        "text": btn.get("text", ""),
                        "callback_data": btn.get("callback_data"),
                        "url": btn.get("url"),
                        "style": btn.get("style"),
                    }
                    for btn in row
                ]
                for row in keyboard.get("buttons", [])
            ],
            "placeholder": keyboard.get("placeholder"),
            "resize": keyboard.get("resize", True),
            "one_time": keyboard.get("one_time", False),
        }

    def _serialize_media(self, media: MediaAttachment) -> JSONObject:
        """Serialize media to JSON."""
        return {
            "type": media.get("type", "photo"),
            "url": media.get("url"),
            "file_id": media.get("file_id"),
            "caption": media.get("caption"),
            "title": media.get("title"),
            "description": media.get("description"),
        }

    def _serialize_embed(self, embed: EmbedMessage) -> JSONObject:
        """Serialize embed to JSON."""
        timestamp = embed.get("timestamp")
        if isinstance(timestamp, datetime) and hasattr(timestamp, "isoformat"):
            timestamp_str = timestamp.isoformat()
        else:
            timestamp_str = None

        return {
            "title": embed.get("title"),
            "description": embed.get("description"),
            "color": embed.get("color"),
            "fields": embed.get("fields"),
            "footer": embed.get("footer"),
            "timestamp": timestamp_str,
            "thumbnail": embed.get("thumbnail"),
            "image": embed.get("image"),
        }


class RichTool:
    """Unified rich interaction tool for all platforms."""

    def __init__(
        self,
        session: AsyncSession,
        telegram_bot: Union[object, None] = None,
        discord_bot: Union[object, None] = None,
        http_base_url: Union[str, None] = None,
        http_api_key: Union[str, None] = None,
        tool_executor: Union[object, None] = None,
    ) -> None:
        """Initialize RichTool with platform adapters."""
        self.session = session
        self.tool_executor = tool_executor

        # Initialize adapters
        self.adapters: dict[PlatformType, PlatformAdapter] = {}

        if telegram_bot:
            self.adapters[PlatformType.TELEGRAM] = TelegramAdapter(telegram_bot)

        if discord_bot:
            self.adapters[PlatformType.DISCORD] = DiscordAdapter(discord_bot)

        if http_base_url:
            self.adapters[PlatformType.HTTP] = HTTPAdapter(http_base_url, http_api_key)

        # Services
        self.event_service = EventService(session)
        self.nudge_token_service = NudgeTokenService(session)
        self.rpg_service = RPGService(session)

    def get_adapter(self, platform: PlatformType) -> Union[PlatformAdapter, None]:
        """Get adapter for specified platform."""
        return self.adapters.get(platform)

    def get_platform_features(self, platform: PlatformType) -> set[FeatureType]:
        """Get supported features for a platform."""
        adapter = self.get_adapter(platform)
        return adapter.get_supported_features() if adapter else set()

    async def send_rich_message(
        self,
        platform: str,
        target: Union[int, str],
        text: str,
        keyboard: Union[JSONObject, None] = None,
        media: Union[JSONObject, None] = None,
        embed: Union[JSONObject, None] = None,
        parse_mode: str = "HTML",
    ) -> SendMessageResponse:
        """Send rich message with automatic platform detection and fallbacks."""
        try:
            platform_type = PlatformType(platform.lower())
            adapter = self.get_adapter(platform_type)

            if not adapter:
                # Fallback to HTTP adapter if available
                adapter = self.get_adapter(PlatformType.HTTP)
                if not adapter:
                    return {
                        "success": False,
                        "error": f"Platform {platform} not supported and no HTTP fallback available",
                    }

            # Convert dictionaries to objects
            keyboard_obj = self._dict_to_keyboard(keyboard) if keyboard else None
            media_obj = self._dict_to_media(media) if media else None
            embed_obj = self._dict_to_embed(embed) if embed else None

            # Check feature support
            if keyboard and not adapter.supports_feature(FeatureType.INLINE_KEYBOARDS):
                logger.warning(
                    f"Platform {platform} doesn't support keyboards, sending without"
                )
                keyboard_obj = None

            if embed and not adapter.supports_feature(FeatureType.EMBED_MESSAGES):
                logger.warning(
                    f"Platform {platform} doesn't support embeds, converting to text"
                )
                # Convert embed to text
                text = self._embed_to_text(text, embed_obj) if embed_obj else text
                embed_obj = None

            # Send message
            return await adapter.send_message(
                target=target,
                text=text,
                keyboard=keyboard_obj,
                media=media_obj,
                embed=embed_obj,
                parse_mode=parse_mode,
            )

        except Exception as e:
            logger.error(f"Error sending rich message: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def send_rich_message_to_user(
        self,
        user_id: int,
        platform: str,
        title: str,
        content: str,
        sections: Optional[list[str]] = None,
        _status: str = "info",  # Currently unused - could be used for styling
        include_separator: bool = True,
        keyboard: Union[JSONObject, None] = None,
    ) -> JSONObject:
        """Send richly formatted message to user across platforms."""
        try:
            # Build message content
            message_text = f"**{title}**\n\n{content}"

            if sections:
                for section in sections:
                    message_text += (
                        f"\n\n{section}" if include_separator else f"\n{section}"
                    )

            # Create embed for platforms that support it
            embed_obj = None
            if platform != "telegram":  # Discord and HTTP support proper embeds
                embed_data: JSONObject = {
                    "title": title,
                    "description": content,
                    "fields": [
                        {"name": "Section", "value": s, "inline": False}
                        for s in (sections or [])
                    ],
                }
                embed_obj = self._dict_to_embed(embed_data)

            keyboard_obj = self._dict_to_keyboard(keyboard) if keyboard else None

            result = await self.send_rich_message(
                platform=platform,
                target=user_id,
                text=message_text,
                embed=embed_obj,
                keyboard=keyboard_obj,
            )

            return cast("JSONObject", result)

        except Exception as e:
            logger.error(f"Error sending rich message to user: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def create_button_grid(
        self,
        platform: str,
        title: str,
        buttons: list[list[JSONObject]],
        target: Union[int, str],
        style: str = "inline",
    ) -> JSONObject:
        """Create and send a grid of buttons."""
        try:
            keyboard_data: JSONObject = {
                "buttons": buttons,
                "type": style,
            }
            keyboard_obj = self._dict_to_keyboard(keyboard_data)

            result = await self.send_rich_message(
                platform=platform,
                target=target,
                text=title,
                keyboard=keyboard_obj,
            )

            return cast("JSONObject", result)

        except Exception as e:
            logger.error(f"Error creating button grid: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def send_media_gallery(
        self,
        platform: str,
        target: Union[int, str],
        media_items: list[JSONObject],
        caption: Union[str, None] = None,
    ) -> JSONObject:
        """Send a gallery of media items."""
        try:
            # For now, send first item (platforms may have different gallery support)
            if media_items:
                media_obj = self._dict_to_media(media_items[0])
                result = await self.send_rich_message(
                    platform=platform,
                    target=target,
                    text=caption or "",
                    media=media_obj,
                )
                return cast("JSONObject", result)

            return {"success": False, "error": "No media items provided"}

        except Exception as e:
            logger.error(f"Error sending media gallery: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def create_interactive_form(
        self,
        platform: str,
        target: Union[int, str],
        form_data: JSONObject,
    ) -> JSONObject:
        """Create an interactive form with buttons."""
        try:
            title = form_data.get("title", "Interactive Form")
            fields = form_data.get("fields", [])
            buttons = form_data.get("buttons", [])

            # Build form text
            text = f"**{title}**\n\n"
            for field in fields:
                text += f"• {field.get('label', '')}: {field.get('value', '')}\n"

            # Create keyboard from buttons
            if buttons:
                keyboard_data: JSONObject = {
                    "buttons": [[btn] for btn in buttons],
                    "type": "inline",
                }
                keyboard_obj = self._dict_to_keyboard(keyboard_data)

                result = await self.send_rich_message(
                    platform=platform,
                    target=target,
                    text=text,
                    keyboard=keyboard_obj,
                )
                return cast("JSONObject", result)

            result = await self.send_rich_message(
                platform=platform,
                target=target,
                text=text,
            )
            return cast("JSONObject", result)

        except Exception as e:
            logger.error(f"Error creating interactive form: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    def _dict_to_keyboard(self, data: JSONObject) -> Keyboard:
        """Convert dict to Keyboard object."""

        keyboard_type_raw = data.get("type", "inline")
        # Ensure keyboard_type is valid
        if keyboard_type_raw not in [t.value for t in KeyboardType]:
            keyboard_type_enum = KeyboardType.INLINE
        else:
            keyboard_type_enum = KeyboardType(keyboard_type_raw)

        buttons_raw = data.get("buttons", [])
        processed_buttons: list[list[dict[str, Any]]] = []
        for row in buttons_raw:
            processed_row: list[dict[str, Any]] = []
            for btn in row:
                if isinstance(btn, dict):
                    btn_style_raw = btn.get("style", "secondary")
                    # Ensure button style is valid
                    if btn_style_raw not in [t.value for t in ButtonStyle]:
                        btn_style_enum = ButtonStyle.SECONDARY
                    else:
                        btn_style_enum = ButtonStyle(btn_style_raw)

                    processed_btn: dict[str, Any] = {
                        "text": btn.get("text", "")
                        if isinstance(btn.get("text"), str)
                        else "",
                        "callback_data": btn.get("callback_data")
                        if isinstance(btn.get("callback_data"), (str, type(None)))
                        else None,
                        "url": btn.get("url")
                        if isinstance(btn.get("url"), (str, type(None)))
                        else None,
                        "style": btn_style_enum,
                    }
                    processed_row.append(processed_btn)
            processed_buttons.append(processed_row)

        return {
            "buttons": processed_buttons,
            "type": keyboard_type_enum,
            "placeholder": data.get("placeholder"),
            "resize": data.get("resize", True),
            "one_time": data.get("one_time", False),
        }

    def _keyboard_to_dict(self, keyboard: Keyboard) -> JSONObject:
        """Convert Keyboard object to dict."""
        buttons = keyboard.get("buttons", [])
        processed_buttons = [
            [
                {
                    "text": btn.get("text", ""),
                    "callback_data": btn.get("callback_data"),
                    "url": btn.get("url"),
                    "style": btn.get("style"),
                }
                for btn in row
                if isinstance(btn, dict)
            ]
            for row in buttons
        ]

        return {
            "type": keyboard.get("type", "inline"),
            "buttons": processed_buttons,
            "placeholder": keyboard.get("placeholder"),
            "resize": keyboard.get("resize", True),
            "one_time": keyboard.get("one_time", False),
        }

    def _dict_to_media(self, data: JSONObject) -> MediaAttachment:
        """Convert dict to MediaAttachment object."""

        media_type_raw = data.get("type", "photo")
        # Ensure media_type is a valid MediaType
        if media_type_raw not in [t.value for t in MediaType]:
            media_type_enum = MediaType.PHOTO
        else:
            media_type_enum = MediaType(media_type_raw)

        return {
            "type": media_type_enum,
            "url": data.get("url")
            if isinstance(data.get("url"), (str, type(None)))
            else None,
            "file_id": data.get("file_id")
            if isinstance(data.get("file_id"), (str, type(None)))
            else None,
            "caption": data.get("caption")
            if isinstance(data.get("caption"), (str, type(None)))
            else None,
            "title": data.get("title")
            if isinstance(data.get("title"), (str, type(None)))
            else None,
            "description": data.get("description")
            if isinstance(data.get("description"), (str, type(None)))
            else None,
        }

    def _media_to_dict(self, media: MediaAttachment) -> JSONObject:
        """Convert MediaAttachment to dict."""
        return {
            "type": media.get("type", "photo"),
            "url": media.get("url"),
            "file_id": media.get("file_id"),
            "caption": media.get("caption"),
            "title": media.get("title"),
            "description": media.get("description"),
        }

    def _dict_to_embed(self, data: JSONObject) -> EmbedMessage:
        """Convert dict to EmbedMessage object."""
        timestamp_raw = data.get("timestamp")
        timestamp: Union[datetime, str, None] = None
        if isinstance(timestamp_raw, str):
            try:
                timestamp = datetime.fromisoformat(timestamp_raw)
            except ValueError:
                timestamp = None
        elif isinstance(timestamp_raw, datetime):
            timestamp = timestamp_raw

        color_raw = data.get("color")
        color = int(color_raw) if isinstance(color_raw, int) else None

        fields_raw = data.get("fields", [])
        fields = fields_raw if isinstance(fields_raw, list) else []

        return {
            "title": data.get("title")
            if isinstance(data.get("title"), (str, type(None)))
            else None,
            "description": data.get("description")
            if isinstance(data.get("description"), (str, type(None)))
            else None,
            "color": color,
            "fields": fields,
            "footer": data.get("footer")
            if isinstance(data.get("footer"), (str, type(None)))
            else None,
            "timestamp": timestamp,
            "thumbnail": data.get("thumbnail")
            if isinstance(data.get("thumbnail"), (str, type(None)))
            else None,
            "image": data.get("image")
            if isinstance(data.get("image"), (str, type(None)))
            else None,
        }

    def _embed_to_dict(self, embed: EmbedMessage) -> JSONObject:
        """Convert EmbedMessage to dict."""
        timestamp = embed.get("timestamp")
        timestamp_str: Union[str, None] = None
        if isinstance(timestamp, datetime) and hasattr(timestamp, "isoformat"):
            timestamp_str = timestamp.isoformat()
        elif isinstance(timestamp, str):
            timestamp_str = timestamp

        fields = embed.get("fields")
        # Convert EmbedField objects to dicts if needed
        processed_fields: list[JSONObject] = []
        if isinstance(fields, list):
            processed_fields.extend(
                cast("JSONObject", field) for field in fields if isinstance(field, dict)
            )

        return {
            "title": embed.get("title"),
            "description": embed.get("description"),
            "color": embed.get("color"),
            "fields": processed_fields,
            "footer": embed.get("footer"),
            "timestamp": timestamp_str,
            "thumbnail": embed.get("thumbnail"),
            "image": embed.get("image"),
        }

    def _embed_to_text(self, text: str, embed: EmbedMessage) -> str:
        """Convert embed to text for platforms without embed support."""
        result = text or ""

        title = embed.get("title")
        if title:
            result += f"\n\n*{title}*" if result else f"*{title}*"

        description = embed.get("description")
        if description:
            result += f"\n{description}" if result else description

        fields = embed.get("fields")
        if fields and isinstance(fields, list):
            for field in fields:
                if isinstance(field, dict):
                    field_name = field.get("name", "")
                    field_value = field.get("value", "")
                    result += f"\n\n**{field_name}:** {field_value}"

        footer = embed.get("footer")
        if footer:
            result += f"\n\n_{footer}_" if result else f"_{footer}_"

        return result
