"""Telegram type definitions for DCMAIDBOT API

Unified request types for Telegram, HTTP, and Discord bot entry points.
"""

from collections.abc import Callable
from typing import Optional, TypedDict, Union

from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.types.shared_types import JSONValue


class UnifiedBotRequest(TypedDict):
    """Unified request object for all bot entry points (Telegram, HTTP, Discord)"""

    user_id: int
    message: str
    command: Optional[str]
    is_admin: bool
    room_id: str
    chat_id: int
    user: Optional[dict[str, str]]
    json: Callable[[], dict[str, Union[str, int, float, bool]]]
    app: dict[str, Union[str, int, float, bool]]


def create_unified_request_from_telegram(
    message: Message, db_session: AsyncSession
) -> UnifiedBotRequest:
    """Create unified request from Telegram message"""
    import os

    if not message.from_user:
        raise ValueError("Message must have from_user")

    user_id = message.from_user.id
    message_text = message.text or ""
    chat_id = message.chat.id

    # Extract command if present
    command = None
    if message_text.startswith("/"):
        parts = message_text.split()
        command = parts[0].lower()

    # Check admin status with legacy support
    # Support for new TG_ADMIN_IDS with fallback to legacy ADMIN_IDS
    admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
    admin_ids = [
        int(id_str.strip()) for id_str in admin_ids_env.split(",") if id_str.strip()
    ]
    is_admin = user_id in admin_ids

    # Build user data
    user_data = (
        {
            "username": message.from_user.username,
            "first_name": message.from_user.first_name,
            "last_name": message.from_user.last_name,
            "language_code": message.from_user.language_code,
        }
        if message.from_user.username
        else None
    )

    # Create copy for json method with correct types
    json_data: dict[str, Union[str, int, float, bool]] = {
        "user_id": user_id,
        "message": message_text,
        "command": command or "",
        "is_admin": is_admin,
        "room_id": str(chat_id),
        "chat_id": chat_id,
    }

    return UnifiedBotRequest(
        user_id=user_id,
        message=message_text,
        command=command,
        is_admin=is_admin,
        room_id=str(chat_id),
        chat_id=chat_id,
        user=user_data,
        json=lambda: json_data,
        app={"db_session": db_session},
    )


def create_unified_request_from_http(
    request_data: dict[str, JSONValue], db_session: AsyncSession
) -> UnifiedBotRequest:
    """Create unified request from HTTP call data"""
    # Default values
    user_id = int(request_data.get("user_id", 0))
    message = str(request_data.get("message", ""))
    command = request_data.get("command")
    room_id = str(
        request_data.get("room_id", str(request_data.get("chat_id", user_id)))
    )
    chat_id = int(request_data.get("chat_id", user_id))
    is_admin = bool(request_data.get("is_admin", False))
    user = request_data.get("user")

    # Create copy for json method with correct types
    json_data: dict[str, Union[str, int, float, bool]] = {
        "user_id": user_id,
        "message": message,
        "command": command or "",
        "is_admin": is_admin,
        "room_id": room_id,
        "chat_id": chat_id,
    }

    return UnifiedBotRequest(
        user_id=user_id,
        message=message,
        command=command,
        is_admin=is_admin,
        room_id=room_id,
        chat_id=chat_id,
        user=user,
        json=lambda: json_data,
        app={"db_session": db_session},
    )


def create_unified_request_from_discord(
    message: dict[str, JSONValue], db_session: AsyncSession
) -> UnifiedBotRequest:
    """Create unified request from Discord message"""
    import os

    # Extract Discord-specific data
    author = message.get("author", {})
    user_id = int(str(author.get("id", 0)))
    message_text = str(message.get("content", ""))
    channel_id = int(str(message.get("channel_id", 0)))
    guild_id = message.get("guild_id")  # May be None for DMs

    # Determine room_id
    room_id = str(guild_id) if guild_id else str(channel_id)

    # Extract command if present (Discord slash commands)
    command = None
    # Check for slash command interactions
    if "interaction" in message:
        interaction = message["interaction"]
        if interaction.get("type") == 2:  # ApplicationCommand
            command_name = interaction.get("data", {}).get("name")
            if command_name:
                command = f"/{command_name}"
    # Check for prefix commands
    elif message_text.startswith("/"):
        parts = message_text.split()
        command = parts[0].lower()

    # Check admin status with legacy support
    # Support for new TG_ADMIN_IDS with fallback to legacy ADMIN_IDS
    admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
    admin_ids = [
        int(id_str.strip()) for id_str in admin_ids_env.split(",") if id_str.strip()
    ]
    is_admin = user_id in admin_ids

    # Build user data with correct type (Dict[str, str])
    user_data: dict[str, str] = {
        "username": str(author.get("username", "")),
        "discriminator": str(author.get("discriminator", "")),
        "global_name": str(author.get("global_name", "")),
        "display_name": str(author.get("display_name", "")),
        "avatar_url": str(author.get("avatar", "")),
        "bot": str(author.get("bot", False)),
    }

    # Create copy for json method with correct types
    json_data: dict[str, Union[str, int, float, bool]] = {
        "user_id": user_id,
        "message": message_text,
        "command": command or "",
        "is_admin": is_admin,
        "room_id": room_id,
        "chat_id": channel_id,
    }

    return UnifiedBotRequest(
        user_id=user_id,
        message=message_text,
        command=command,
        is_admin=is_admin,
        room_id=room_id,
        chat_id=channel_id,
        user=user_data,
        json=lambda: json_data,
        app={"db_session": db_session},
    )
