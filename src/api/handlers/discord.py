import logging
from typing import Optional, TypedDict, cast

from src.api.handlers.call import handle_command
from src.api.handlers.call import handle_message as handle_message_content
from src.api.telegram_types import create_unified_request_from_discord
from src.core.types.shared_types import JSONValue
from src.infrastructure.database.service import AsyncSessionLocal

"""
Discord Handlers - Bridge between Discord events and unified call handler

This module provides handlers for Discord events and converts them to the
unified request format that the call_handler understands, enabling seamless
multi-platform functionality."""


# Discord-specific TypedDict definitions for proper typing
class DiscordUser(TypedDict, total=False):
    """Discord user object."""

    id: str
    username: str
    discriminator: str
    global_name: str
    display_name: str
    avatar: str
    bot: bool


class DiscordChannel(TypedDict, total=False):
    """Discord channel object."""

    id: str
    type: int
    name: str


class DiscordInteractionData(TypedDict, total=False):
    """Discord interaction data."""

    name: str
    options: list[dict[str, JSONValue]]


class DiscordInteraction(TypedDict, total=False):
    """Discord interaction object."""

    id: str
    type: int
    data: DiscordInteractionData
    channel: DiscordChannel


class DiscordMessage(TypedDict, total=False):
    """Discord message object."""

    id: str
    author: DiscordUser
    content: str
    channel_id: str
    guild_id: Optional[str]
    interaction: DiscordInteraction
    member: dict[str, JSONValue]  # Simplified for compatibility


class DiscordResponse(TypedDict, total=False):
    """Discord handler response format."""

    status: str
    response: str
    command_handled: Optional[str]
    platform: str
    error: Optional[str]
    message: Optional[str]


class DiscordCommandInfo(TypedDict, total=False):
    """Discord command information for registration."""

    name: str
    description: str
    admin_only: bool
    friend_only: bool
    public: bool


logger = logging.getLogger(__name__)


class DiscordEventHandler:
    """Handles Discord events and forwards them to the unified call handler."""

    @staticmethod
    async def handle_message(message: dict[str, JSONValue]) -> DiscordResponse:
        """Handle incoming Discord message and convert to unified response.

        Args:
            message: Discord message object as dict

        Returns:
            Dict containing response data for Discord
        """
        try:
            # Create database session
            async with AsyncSessionLocal() as session:
                # Convert Discord message to unified request
                unified_request = create_unified_request_from_discord(message, session)

                # Extract relevant info from unified request
                user_id = unified_request["user_id"]
                message_text = unified_request["message"]
                command = unified_request["command"]
                is_admin = unified_request["is_admin"]

                # Handle command or message directly
                if command and message_text.startswith("/"):
                    response_text = await handle_command(command, user_id, is_admin)
                    command_handled = command
                else:
                    response_text = await handle_message_content(
                        message_text, user_id, is_admin
                    )
                    command_handled = None

                # Format response for Discord
                return DiscordResponse(
                    status="success",
                    response=response_text,
                    command_handled=command_handled,
                    platform="discord",
                )

        except Exception as e:
            # Safely extract user ID with proper type casting
            author_dict = cast("Optional[dict[str, JSONValue]]", message.get("author"))
            user_id = "unknown"
            if isinstance(author_dict, dict):
                user_id = str(author_dict.get("id", "unknown"))

            logger.error(
                f"Error handling Discord message from {user_id}: {e}", exc_info=True
            )
            return DiscordResponse(
                status="error",
                response=(
                    "❌ Sorry, I encountered an error while processing your message."
                ),
                platform="discord",
                error=str(e),
            )

    @staticmethod
    async def handle_slash_command(
        interaction: dict[str, JSONValue],
    ) -> DiscordResponse:
        """Handle Discord slash command interaction.

        Args:
            interaction: Discord interaction object as dict

        Returns:
            Dict containing response data for Discord interaction
        """
        try:
            # Extract interaction data with proper type casting
            data_dict = cast("Optional[dict[str, JSONValue]]", interaction.get("data"))
            command_name = ""
            options = []

            if isinstance(data_dict, dict):
                command_name = str(data_dict.get("name", ""))
                options_list = data_dict.get("options", [])
                if isinstance(options_list, list):
                    options = options_list

            # Build command string with options
            command_str = f"/{command_name}"
            if options:
                option_strs = []
                for option in options:
                    if isinstance(option, dict):
                        value = option.get("value", "")
                        option_strs.append(str(value))
                command_str += " " + " ".join(option_strs)

            # Safely extract nested objects with proper type casting
            member_dict = cast(
                "Optional[dict[str, JSONValue]]", interaction.get("member")
            )
            author_data: Optional[dict[str, JSONValue]] = None
            if isinstance(member_dict, dict):
                user_data = cast(
                    "Optional[dict[str, JSONValue]]", member_dict.get("user")
                )
                if isinstance(user_data, dict):
                    author_data = user_data
            else:
                # Fallback to user field
                user_data = cast(
                    "Optional[dict[str, JSONValue]]", interaction.get("user")
                )
                if isinstance(user_data, dict):
                    author_data = user_data

            channel_dict = cast(
                "Optional[dict[str, JSONValue]]", interaction.get("channel")
            )
            channel_type = None
            if isinstance(channel_dict, dict):
                channel_type = channel_dict.get("type")

            # Create message-like object for unified processing
            message: dict[str, JSONValue] = {
                "author": author_data if author_data else {},
                "content": command_str,
                "channel_id": interaction.get("channel_id"),
                "guild_id": interaction.get("guild_id"),
                "channel_type": channel_type,
                "interaction": interaction,
                "id": interaction.get("id"),
            }

            # Handle as regular message
            return await DiscordEventHandler.handle_message(message)

        except Exception as e:
            # Safely extract user ID from nested structure
            user_id = "unknown"
            member_dict = cast(
                "Optional[dict[str, JSONValue]]", interaction.get("member")
            )
            if isinstance(member_dict, dict):
                user_data = cast(
                    "Optional[dict[str, JSONValue]]", member_dict.get("user")
                )
                if isinstance(user_data, dict):
                    user_id = str(user_data.get("id", "unknown"))

            logger.error(
                f"Error handling Discord slash command from {user_id}: {e}",
                exc_info=True,
            )
            return DiscordResponse(
                status="error",
                response=(
                    "❌ Sorry, I encountered an error while processing your command."
                ),
                platform="discord",
                error=str(e),
            )

    @staticmethod
    async def handle_ready(user_data: dict[str, JSONValue]) -> DiscordResponse:
        """Handle Discord ready event.

        Args:
            user_data: Discord user data

        Returns:
            Ready status response
        """
        try:
            username = str(user_data.get("username", "Unknown"))
            user_id = str(user_data.get("id", "Unknown"))

            logger.info(f"Discord bot ready: {username} ({user_id})")

            return DiscordResponse(
                status="success",
                message=f"✅ Discord bot ready as {username}!",
                platform="discord",
            )

        except Exception as e:
            logger.error(f"Error handling Discord ready event: {e}", exc_info=True)
            return DiscordResponse(
                status="error",
                message="❌ Discord ready event failed",
                platform="discord",
                error=str(e),
            )

    @staticmethod
    async def handle_guild_join(guild_data: dict[str, JSONValue]) -> DiscordResponse:
        """Handle Discord guild join event.

        Args:
            guild_data: Discord guild data

        Returns:
            Guild join response
        """
        try:
            guild_name = str(guild_data.get("name", "Unknown Server"))
            guild_id = str(guild_data.get("id", "Unknown"))

            logger.info(f"Discord bot joined guild: {guild_name} ({guild_id})")

            return DiscordResponse(
                status="success",
                message=f"🎉 Joined guild: {guild_name}",
                platform="discord",
            )

        except Exception as e:
            logger.error(f"Error handling Discord guild join: {e}", exc_info=True)
            return DiscordResponse(
                status="error",
                message="❌ Failed to handle guild join",
                platform="discord",
                error=str(e),
            )


# Discord command mappings for slash commands
DISCORD_COMMANDS = {
    "start": "Display welcome message and introduction",
    "help": "Show available commands and help information",
    "status": "Display bot status and system information (admin only)",
    "joke": "Tell a random joke (admin only)",
    "love": "Send a message of love and affection (admin only)",
    "mood": "Check bot's current mood and emotional state (admin only)",
    "memories": "Search or list stored memories (admin only)",
    "api": "Show your API keys (admin and friends only)",
    "add_api_key": "Create a new API key (admin and friends only)",
    "remove_api_key": "Remove an API key (admin and friends only)",
    "friends": "Show friends list (admin only)",
    "add_friend": "Add a user as friend (admin only)",
    "remove_friend": "Remove a friend (admin only)",
    "chat_summary": "Show chat summary statistics (admin only)",
    "broadcast": "Send message to all users (admin only)",
    "search": "Search through stored memories (admin only)",
    "knowledge": "Query knowledge base (admin only)",
    "learn": "Add information to knowledge base (admin only)",
    "rag_analytics": "Show RAG system analytics (admin only)",
    "view_lessons": "List all lessons (admin only)",
    "add_lesson": "Add new lesson (admin only)",
    "edit_lesson": "Edit existing lesson (admin only)",
    "remove_lesson": "Remove lesson (admin only)",
    "reorder_lesson": "Reorder lesson (admin only)",
}


def get_discord_command_info() -> dict[str, DiscordCommandInfo]:
    """Get Discord slash command information for registration.

    Returns:
        Dict of command mappings with descriptions and admin status
    """

    admin_commands = {
        "status",
        "joke",
        "love",
        "mood",
        "memories",
        "friends",
        "add_friend",
        "remove_friend",
        "chat_summary",
        "broadcast",
        "search",
        "knowledge",
        "learn",
        "rag_analytics",
        "view_lessons",
        "add_lesson",
        "edit_lesson",
        "remove_lesson",
        "reorder_lesson",
    }

    friend_commands = {"api", "add_api_key", "remove_api_key"}
    public_commands = {"start", "help"}

    command_info: dict[str, DiscordCommandInfo] = {}
    for cmd_name, description in DISCORD_COMMANDS.items():
        is_admin = cmd_name in admin_commands
        is_friend = cmd_name in friend_commands
        is_public = cmd_name in public_commands

        command_info[cmd_name] = DiscordCommandInfo(
            name=cmd_name,
            description=description,
            admin_only=is_admin,
            friend_only=is_friend,
            public=is_public,
        )

    return command_info
