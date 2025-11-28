"""
Discord Friends Service Integration
==================================

Discord-specific integration for the Friends System.
Provides Discord bot commands, webhooks, and notifications for friend functionality.

Type-safe implementation with comprehensive Discord.py integration patterns."""

import asyncio
import contextlib
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Optional, Union

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from discord.app_commands import CommandTree


from src.core.services.discord_service import DiscordService
from src.core.types.friends_types import (
    DiscordFriendConfig,
    DiscordFriendResponse,
    DiscordNotificationPayload,
    FriendListEntry,
    FriendRequestData,
    JSONData,
)

# Temporarily disabled - using robo-friendship system instead
# from src.users.friendship.service import FriendService, get_friend_service

logger = logging.getLogger(__name__)


class DiscordFriendsService:
    """Discord-specific Friends System integration with type safety."""

    def __init__(self, discord_service: DiscordService) -> None:
        """Initialize Discord friends service with full type safety."""
        self.discord_service = discord_service
        # Temporarily disabled - using robo-friendship system instead
        # self.friend_service: FriendService = get_friend_service()
        self.config: DiscordFriendConfig = {
            "enable_friend_requests": True,
            "auto_accept_requests": False,
            "notification_channel_id": None,
            "log_requests": True,
            "max_friends_per_user": 100,
            "request_timeout_hours": 72,
            "blocked_users": [],
            "role_based_permissions": {},
            "webhook_settings": {},
        }
        self._command_tree: Optional[CommandTree] = None
        self._notification_queue: Optional[
            asyncio.Queue[DiscordNotificationPayload]
        ] = None
        self._notification_task: Optional[asyncio.Task[None]] = None

    async def handle_discord_friend_request(
        self, interaction: discord.Interaction, target_user_id: str
    ) -> DiscordFriendResponse:
        """Handle Discord friend request interaction with comprehensive type safety."""
        if not interaction.user or not interaction.guild:
            return self._create_error_response(
                "Invalid interaction context",
                "discord_friend_request",
                interaction.user.id if interaction.user else 0,
            )

        try:
            # Validate and parse target user ID
            requester_id: int = interaction.user.id
            target_id: int = int(target_user_id)

            # Validate friend requests are enabled
            if not self.config.get("enable_friend_requests", True):
                return self._create_error_response(
                    "Friend requests are currently disabled",
                    "discord_friend_request",
                    requester_id,
                )

            # Check if user is blocked
            blocked_users = self.config.get("blocked_users", [])
            if target_id in blocked_users or requester_id in blocked_users:
                return self._create_error_response(
                    "Cannot send friend request to blocked user",
                    "discord_friend_request",
                    requester_id,
                )

            # Check maximum friends limit
            current_friends = await self.friend_service.get_friends_count(requester_id)
            max_friends = self.config.get("max_friends_per_user", 100)
            if current_friends >= max_friends:
                return self._create_error_response(
                    f"Maximum friends limit reached ({max_friends})",
                    "discord_friend_request",
                    requester_id,
                )

            # Send friend request through FriendService
            result: DiscordFriendResponse = await self.friend_service.add_friend(
                requester_id, target_id
            )

            if result["success"] and result["request_id"]:
                # Queue Discord notification
                await self._queue_friend_request_notification(
                    requester_id, target_id, result["request_id"]
                )

                response_message = (
                    f"✅ **Friend request sent to user {target_id}!**\n"
                    f"Request ID: `{result['request_id']}`"
                )
            else:
                response_message = f"❌ **Failed to send friend request:** {result.get('error', 'Unknown error')}"

            # Respond to interaction with proper error handling
            try:
                await interaction.response.send_message(
                    response_message, ephemeral=True
                )
            except discord.InteractionResponded:
                # Fallback for already responded interactions
                await interaction.followup.send(response_message, ephemeral=True)

            # Log the action if enabled
            if self.config.get("log_requests", True):
                logger.info(
                    f"Discord friend request: {requester_id} -> {target_id}, success: {result['success']}"
                )

            return result

        except ValueError as e:
            logger.warning(
                f"Invalid target user ID '{target_user_id}' from user {interaction.user.id}: {e}"
            )
            return self._create_error_response(
                "Invalid user ID format. Please provide a numeric user ID.",
                "discord_friend_request",
                interaction.user.id,
            )
        except discord.Forbidden:
            return self._create_error_response(
                "Missing permissions to send friend requests",
                "discord_friend_request",
                interaction.user.id,
            )
        except discord.HTTPException as e:
            logger.error(f"Discord API error handling friend request: {e}")
            return self._create_error_response(
                f"Discord API error: {e!s}",
                "discord_friend_request",
                interaction.user.id,
            )
        except Exception as e:
            logger.error(
                f"Unexpected error handling Discord friend request: {e}", exc_info=True
            )
            return self._create_error_response(
                "An unexpected error occurred while processing your friend request",
                "discord_friend_request",
                interaction.user.id,
            )

    async def handle_discord_accept_request(
        self, interaction: discord.Interaction, request_id: str
    ) -> DiscordFriendResponse:
        """Handle Discord accept friend request interaction with comprehensive validation."""
        if not interaction.user or not interaction.guild:
            return self._create_error_response(
                "Invalid interaction context",
                "discord_accept_request",
                interaction.user.id if interaction.user else 0,
            )

        try:
            user_id: int = interaction.user.id

            # Validate request ID format
            if not request_id or not isinstance(request_id, str):
                return self._create_error_response(
                    "Invalid request ID format", "discord_accept_request", user_id
                )

            # Accept friend request through FriendService
            result: DiscordFriendResponse = (
                await self.friend_service.accept_friend_request(user_id, request_id)
            )

            if (
                result["success"]
                and result.get("data")
                and isinstance(result["data"], dict)
            ):
                friend_id = result["data"].get("friend_id")
                if friend_id and isinstance(friend_id, int):
                    # Queue celebration notification
                    await self._queue_friendship_notification(
                        user_id, friend_id, "accepted"
                    )

                    response_message = (
                        f"🎉 **Friendship established!**\n"
                        f"You are now friends with user {friend_id}!"
                    )
                else:
                    logger.error(
                        f"Invalid friend_id in accept response: {result['data']}"
                    )
                    response_message = "✅ **Friend request accepted!**"
            else:
                response_message = f"❌ **Failed to accept request:** {result.get('error', 'Unknown error')}"

            # Respond to interaction with proper error handling
            try:
                await interaction.response.send_message(
                    response_message, ephemeral=True
                )
            except discord.InteractionResponded:
                await interaction.followup.send(response_message, ephemeral=True)

            # Log the action if enabled
            if self.config.get("log_requests", True):
                logger.info(
                    f"Discord accept request: {user_id} accepted {request_id}, success: {result['success']}"
                )

            return result

        except discord.Forbidden:
            return self._create_error_response(
                "Missing permissions to accept friend requests",
                "discord_accept_request",
                interaction.user.id,
            )
        except discord.HTTPException as e:
            logger.error(f"Discord API error accepting friend request: {e}")
            return self._create_error_response(
                f"Discord API error: {e!s}",
                "discord_accept_request",
                interaction.user.id,
            )
        except Exception as e:
            logger.error(
                f"Unexpected error accepting Discord friend request: {e}", exc_info=True
            )
            return self._create_error_response(
                "An unexpected error occurred while accepting the friend request",
                "discord_accept_request",
                interaction.user.id,
            )

    # Helper methods for improved type safety and error handling
    def _create_error_response(
        self,
        message: str,
        operation: str,
        user_id: int,
        data: Optional[JSONData] = None,
        request_id: Optional[str] = None,
    ) -> DiscordFriendResponse:
        """Create standardized error response with type safety."""
        return {
            "success": False,
            "message": message,
            "error": message,
            "user_id": user_id,
            "platform": "discord",
            "operation": operation,
            "data": data,
            "request_id": request_id,
        }

    async def send_discord_friends_list(self, interaction: discord.Interaction) -> None:
        """Send user's friends list via Discord with enhanced formatting and error handling."""
        if not interaction.user or not interaction.guild:
            await self._send_interaction_error(
                interaction, "Invalid interaction context"
            )
            return

        try:
            user_id: int = interaction.user.id

            # Get friends list with type safety
            friends: list[FriendListEntry] = await self.friend_service.list_friends(
                user_id
            )

            if not friends:
                embed = discord.Embed(
                    title="👥 Friends List",
                    description="You don't have any friends yet!\n\nUse `/add_friend <user_id>` to send a friend request.",
                    color=discord.Color.light_grey(),
                )
                embed.set_footer(text="Start making friends today!")

                await self._send_embed_response(interaction, embed)
                return

            # Create Discord embed for friends list with enhanced formatting
            embed = discord.Embed(
                title=f"👥 Your Friends ({len(friends)} total)",
                description=f"You have {len(friends)} friends on the platform!",
                color=discord.Color.blue(),
            )

            # Add friends with proper validation
            for i, friend in enumerate(friends, 1):
                if not isinstance(friend, dict):
                    continue

                friend_id = friend.get("friend_id")
                friendship_date = friend.get("friendship_date", "")
                is_active = friend.get("is_active", True)
                display_name = friend.get("display_name")
                last_interaction = friend.get("last_interaction")

                if not friend_id or not isinstance(friend_id, int):
                    continue

                # Format friendship date safely
                formatted_date = (
                    friendship_date.split("T")[0]
                    if isinstance(friendship_date, str)
                    else "Unknown"
                )

                # Create status indicator
                status_emoji = "🟢" if is_active else "🔴"

                # Build field value
                field_value = f"📅 Friends since: {formatted_date}\n{status_emoji} Status: {'Active' if is_active else 'Inactive'}"

                if last_interaction:
                    field_value += f"\n💬 Last interaction: {last_interaction}"

                # Use display name if available
                friend_name = display_name if display_name else f"User {friend_id}"

                embed.add_field(
                    name=f"Friend {i}: {friend_name}", value=field_value, inline=False
                )

            # Add footer with helpful information
            embed.set_footer(
                text="Use /remove_friend <user_id> to remove a friend • /pending_requests to see incoming requests"
            )
            embed.set_thumbnail(
                url="https://cdn.discordapp.com/attachments/1083108054387625984/1083114249384161311/friends.png"
            )

            await self._send_embed_response(interaction, embed)

        except discord.Forbidden:
            await self._send_interaction_error(
                interaction, "Missing permissions to view friends list"
            )
        except discord.HTTPException as e:
            logger.error(f"Discord API error sending friends list: {e}")
            await self._send_interaction_error(
                interaction, "Discord API error occurred"
            )
        except Exception as e:
            logger.error(
                f"Unexpected error sending Discord friends list: {e}", exc_info=True
            )
            await self._send_interaction_error(
                interaction,
                "An unexpected error occurred while retrieving your friends list",
            )

    async def send_discord_pending_requests(
        self, interaction: discord.Interaction
    ) -> None:
        """Send user's pending friend requests via Discord with enhanced formatting."""
        if not interaction.user or not interaction.guild:
            await self._send_interaction_error(
                interaction, "Invalid interaction context"
            )
            return

        try:
            user_id: int = interaction.user.id

            # Get pending requests with type safety
            pending_requests: list[
                FriendRequestData
            ] = await self.friend_service.get_pending_requests(user_id)

            if not pending_requests:
                embed = discord.Embed(
                    title="📥 Pending Requests",
                    description="You don't have any pending friend requests.\n\nUse `/add_friend <user_id>` to send friend requests to others!",
                    color=discord.Color.green(),
                )
                embed.set_footer(text="No requests pending ✨")

                await self._send_embed_response(interaction, embed)
                return

            # Create Discord embed for pending requests with enhanced formatting
            embed = discord.Embed(
                title=f"📥 Pending Requests ({len(pending_requests)} total)",
                description=f"You have {len(pending_requests)} friend requests awaiting your response!",
                color=discord.Color.orange(),
            )

            # Process each request with validation
            for i, req in enumerate(pending_requests, 1):
                if not isinstance(req, dict):
                    continue

                from_user = req.get("from_user")
                created_at = req.get("created_at", "")
                request_id = req.get("request_id", "")
                message = req.get("message")

                if not all([from_user, request_id]) or not isinstance(from_user, int):
                    continue

                # Format creation date safely
                created_date = (
                    created_at.split("T")[0]
                    if isinstance(created_at, str)
                    else "Unknown"
                )

                # Build field value
                field_value = f"👤 From: User {from_user}\n📅 Date: {created_date}\n🆔 Request ID: `{request_id}`"

                # Add custom message if present
                if message:
                    field_value += f"\n💬 Message: {message}"

                field_value += f"\n\n✅ **Accept with:** `/accept_request {request_id}`"

                embed.add_field(
                    name=f"Request {i}: From User {from_user}",
                    value=field_value,
                    inline=False,
                )

            # Add helpful footer
            embed.set_footer(
                text="Click a request ID and use /accept_request to accept • Requests expire after 72 hours"
            )
            embed.set_thumbnail(
                url="https://cdn.discordapp.com/attachments/1083108054387625984/1083114250097764426/pending.png"
            )

            await self._send_embed_response(interaction, embed)

        except discord.Forbidden:
            await self._send_interaction_error(
                interaction, "Missing permissions to view pending requests"
            )
        except discord.HTTPException as e:
            logger.error(f"Discord API error sending pending requests: {e}")
            await self._send_interaction_error(
                interaction, "Discord API error occurred"
            )
        except Exception as e:
            logger.error(
                f"Unexpected error sending Discord pending requests: {e}", exc_info=True
            )
            await self._send_interaction_error(
                interaction,
                "An unexpected error occurred while retrieving pending requests",
            )

    # Helper methods for Discord interaction handling
    async def _send_interaction_error(
        self, interaction: discord.Interaction, error_message: str
    ) -> None:
        """Send error message with proper Discord interaction handling."""
        try:
            embed = discord.Embed(
                title="❌ Error", description=error_message, color=discord.Color.red()
            )
            embed.set_footer(
                text="Please try again or contact support if the issue persists"
            )

            if not interaction.response.is_done():
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            logger.error(f"Failed to send error interaction message: {e}")

    async def _send_embed_response(
        self, interaction: discord.Interaction, embed: discord.Embed
    ) -> None:
        """Send embed response with proper Discord interaction handling."""
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            logger.error(f"Failed to send embed interaction message: {e}")

    # Notification queue methods
    async def _queue_friend_request_notification(
        self, requester_id: int, target_id: int, request_id: str
    ) -> None:
        """Queue friend request notification for asynchronous processing."""
        notification: DiscordNotificationPayload = {
            "notification_type": "friend_request_received",
            "user_id": target_id,
            "friend_id": requester_id,
            "message": f"👥 **New friend request from user {requester_id}!**",
            "embed_data": {
                "title": "👥 New Friend Request",
                "description": (
                    f"User {requester_id} wants to be your friend!\n\n"
                    f"🆔 Request ID: `{request_id}`\n\n"
                    f"Use `/accept_request {request_id}` to accept this request."
                ),
                "color": 0x3498DB,
                "timestamp": datetime.now().isoformat(),
            },
            "component_data": [
                {
                    "type": "button",
                    "label": "✅ Accept",
                    "custom_id": f"accept_friend_{request_id}",
                    "style": "success",
                },
                {
                    "type": "button",
                    "label": "❌ Decline",
                    "custom_id": f"decline_friend_{request_id}",
                    "style": "danger",
                },
            ],
            "timestamp": datetime.now().isoformat(),
            "priority": "normal",
        }

        # Initialize queue if needed
        if self._notification_queue is None:
            self._notification_queue = asyncio.Queue()
        await self._notification_queue.put(notification)

    async def _queue_friendship_notification(
        self, user_id: int, friend_id: int, action: str
    ) -> None:
        """Queue friendship status change notification for asynchronous processing."""
        action_messages = {
            "accepted": f"🎉 **You are now friends with user {friend_id}!**",
            "removed": f"👋 **You are no longer friends with user {friend_id}.**",
            "blocked": f"🚫 **You have blocked user {friend_id}.**",
        }

        action_colors = {"accepted": 0x00FF00, "removed": 0xFF9900, "blocked": 0xFF0000}

        message = action_messages.get(
            action, f"Friend relationship with {friend_id} changed."
        )
        color = action_colors.get(action, 0x3498DB)

        notification: DiscordNotificationPayload = {
            "notification_type": "friendship_update",
            "user_id": user_id,
            "friend_id": friend_id,
            "message": message,
            "embed_data": {
                "title": "👥 Friendship Update",
                "description": message,
                "color": color,
                "timestamp": datetime.now().isoformat(),
            },
            "timestamp": datetime.now().isoformat(),
            "priority": "normal",
        }

        # Initialize queue if needed
        if self._notification_queue is None:
            self._notification_queue = asyncio.Queue()
        await self._notification_queue.put(notification)

    async def start_notification_processor(self) -> None:
        """Start the notification processing task."""
        if self._notification_task is None:
            # Initialize queue when first needed
            if self._notification_queue is None:
                self._notification_queue = asyncio.Queue()
            self._notification_task = asyncio.create_task(self._process_notifications())

    async def stop_notification_processor(self) -> None:
        """Stop the notification processing task."""
        if self._notification_task:
            self._notification_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._notification_task
            self._notification_task = None

    async def _process_notifications(self) -> None:
        """Process notification queue in the background."""
        if self._notification_queue is None:
            logger.warning(
                "Notification queue not initialized, cannot process notifications"
            )
            return

        logger.info("Starting Discord Friends notification processor")
        try:
            while True:
                # PERF203: try-except within loop is acceptable for processing loop
                # ruff: noqa: PERF203
                try:
                    notification = await self._notification_queue.get()
                    await self._send_notification(notification)
                    self._notification_queue.task_done()
                except Exception as e:
                    logger.error(f"Error processing notification: {e}", exc_info=True)
        except asyncio.CancelledError:
            logger.info("Discord Friends notification processor stopped")
            raise

    async def _send_notification(
        self, notification: DiscordNotificationPayload
    ) -> None:
        """Send notification via Discord service with proper error handling."""
        try:
            if not self.discord_service.is_connected:
                logger.warning("Discord service not connected, skipping notification")
                return

            from src.core.types.rich_types import (
                Embed,
                MessageType,
                RichContent,
            )

            # Create embed if embed data is provided
            embeds: list[Embed] = []
            embed_data = notification.get("embed_data")
            if embed_data and isinstance(embed_data, dict):
                embed = Embed(
                    title=embed_data.get("title", ""),
                    description=embed_data.get("description", ""),
                    color=embed_data.get("color", 0x3498DB),
                )
                embeds.append(embed)

            # Create RichContent
            rich_content = RichContent(
                content=notification.get("message", ""),
                message_type=MessageType.NOTIFICATION,
                embeds=embeds,
            )

            # Send notification
            await self.discord_service.send_message(
                notification["user_id"], rich_content
            )

            logger.info(
                f"Notification sent to user {notification['user_id']}: {notification['notification_type']}"
            )

        except Exception as e:
            logger.error(f"Failed to send Discord notification: {e}", exc_info=True)

    async def create_discord_slash_commands(self) -> None:
        """Create Discord slash commands for Friends System using proper Discord.py patterns."""
        try:
            if not self.discord_service.bot:
                logger.warning(
                    "Discord bot not available for slash command registration"
                )
                return

            bot = self.discord_service.bot
            self._command_tree = bot.tree

            # Create a temporary cog for slash commands
            class FriendsCommandsCog(
                commands.GroupCog, name="friends", description="Friend system commands"
            ):
                def __init__(self, friends_service: DiscordFriendsService) -> None:
                    super().__init__()
                    self.friends_service = friends_service

                @app_commands.command(
                    name="add", description="Send a friend request to a user"
                )
                @app_commands.describe(
                    user_id="The user ID to send a friend request to"
                )
                async def add_friend_command(
                    self, interaction: discord.Interaction, user_id: str
                ) -> None:
                    """Send a friend request to a user."""
                    await self.friends_service.handle_discord_friend_request(
                        interaction, user_id
                    )

                @app_commands.command(name="list", description="View your friends list")
                async def list_friends_command(
                    self, interaction: discord.Interaction
                ) -> None:
                    """View your friends list."""
                    await self.friends_service.send_discord_friends_list(interaction)

                @app_commands.command(
                    name="pending", description="View pending friend requests"
                )
                async def pending_requests_command(
                    self, interaction: discord.Interaction
                ) -> None:
                    """View pending friend requests."""
                    await self.friends_service.send_discord_pending_requests(
                        interaction
                    )

                @app_commands.command(
                    name="accept", description="Accept a friend request"
                )
                @app_commands.describe(request_id="The request ID to accept")
                async def accept_request_command(
                    self, interaction: discord.Interaction, request_id: str
                ) -> None:
                    """Accept a friend request."""
                    await self.friends_service.handle_discord_accept_request(
                        interaction, request_id
                    )

                @app_commands.command(name="remove", description="Remove a friend")
                @app_commands.describe(user_id="The user ID to remove from friends")
                async def remove_friend_command(
                    self, interaction: discord.Interaction, user_id: str
                ) -> None:
                    """Remove a friend."""
                    # Parse and validate user ID
                    try:
                        target_id = int(user_id)
                        await self.friends_service._handle_discord_remove_friend(
                            interaction, target_id
                        )
                    except ValueError:
                        await interaction.response.send_message(
                            "❌ Invalid user ID format. Please provide a numeric user ID.",
                            ephemeral=True,
                        )

            # Add the cog to the bot
            friends_cog = FriendsCommandsCog(self)
            await bot.add_cog(friends_cog)

            # Sync commands
            await bot.tree.sync()

            logger.info("Discord Friends System slash commands registered successfully")

        except Exception as e:
            logger.error(f"Failed to create Discord slash commands: {e}", exc_info=True)

    async def _handle_discord_remove_friend(
        self, interaction: discord.Interaction, user_id: int
    ) -> None:
        """Handle Discord slash command for removing friend with proper error handling."""
        if not interaction.user or not interaction.guild:
            await self._send_interaction_error(
                interaction, "Invalid interaction context"
            )
            return

        try:
            requester_id = interaction.user.id

            # Remove friend through FriendService
            result = await self.friend_service.remove_friend(requester_id, user_id)

            if result["success"]:
                # Queue notification
                await self._queue_friendship_notification(
                    requester_id, user_id, "removed"
                )

                response_message = f"👋 **Friend removed:** User {user_id}"
            else:
                response_message = f"❌ **Failed to remove friend:** {result.get('error', 'Unknown error')}"

            # Respond to interaction
            try:
                await interaction.response.send_message(
                    response_message, ephemeral=True
                )
            except discord.InteractionResponded:
                await interaction.followup.send(response_message, ephemeral=True)

            # Log the action if enabled
            if self.config.get("log_requests", True):
                logger.info(
                    f"Discord remove friend: {requester_id} removed {user_id}, success: {result['success']}"
                )

        except Exception as e:
            logger.error(f"Error handling Discord remove friend: {e}", exc_info=True)
            await self._send_interaction_error(
                interaction, "An unexpected error occurred while removing the friend"
            )

    def update_config(self, new_config: DiscordFriendConfig) -> None:
        """Update Discord Friends System configuration with validation."""
        # Validate configuration values
        if "max_friends_per_user" in new_config:
            max_friends = new_config["max_friends_per_user"]
            if isinstance(max_friends, int) and (
                max_friends < 0 or max_friends > 10000
            ):
                logger.warning(
                    f"Invalid max_friends_per_user: {max_friends}, using default 100"
                )
                new_config["max_friends_per_user"] = 100

        if "request_timeout_hours" in new_config:
            timeout = new_config["request_timeout_hours"]
            if isinstance(timeout, int) and (
                timeout < 1 or timeout > 168
            ):  # Max 1 week
                logger.warning(
                    f"Invalid request_timeout_hours: {timeout}, using default 72"
                )
                new_config["request_timeout_hours"] = 72

        # Update configuration
        self.config.update(new_config)
        logger.info("Discord Friends System configuration updated")

    async def health_check(self) -> JSONData:
        """Check Discord Friends Service health with comprehensive status."""
        base_health = self.friend_service.health_check()

        # Check notification processor
        notification_processor_status = (
            "running"
            if (self._notification_task and not self._notification_task.done())
            else "stopped"
        )

        # Check Discord service connection
        discord_status = (
            "connected" if self.discord_service.is_connected else "disconnected"
        )

        # Check command tree
        commands_status = "registered" if self._command_tree else "not_registered"

        # Check notification queue size safely
        pending_notifications = (
            self._notification_queue.qsize() if self._notification_queue else 0
        )

        return {
            "discord_friends_service": "healthy",
            "discord_service_status": discord_status,
            "friend_requests_enabled": self.config.get("enable_friend_requests", True),
            "slash_commands_status": commands_status,
            "notification_processor": notification_processor_status,
            "pending_notifications": pending_notifications,
            "base_friend_service": base_health,
            "service_version": "1.0.0",
            "timestamp": datetime.now().isoformat(),
        }

    async def initialize(self) -> Union[str, list, bool]:
        """Initialize the Discord Friends Service."""
        try:
            # Start notification processor
            await self.start_notification_processor()

            # Register slash commands
            await self.create_discord_slash_commands()

            logger.info("Discord Friends Service initialized successfully")
            return True

        except Exception as e:
            logger.error(
                f"Failed to initialize Discord Friends Service: {e}", exc_info=True
            )
            return False

    async def cleanup(self) -> None:
        """Cleanup the Discord Friends Service."""
        try:
            # Stop notification processor
            await self.stop_notification_processor()

            # Clear notification queue if it exists
            if self._notification_queue:
                # PERF203: try-except within loop is acceptable for queue cleanup
                # ruff: noqa: PERF203
                while not self._notification_queue.empty():
                    try:
                        self._notification_queue.get_nowait()
                        self._notification_queue.task_done()
                    except asyncio.QueueEmpty:
                        break
                self._notification_queue = None

            logger.info("Discord Friends Service cleaned up successfully")

        except Exception as e:
            logger.error(
                f"Error during Discord Friends Service cleanup: {e}", exc_info=True
            )

    # Friend system management methods
    async def get_service_statistics(self) -> JSONData:
        """Get comprehensive service statistics."""
        base_health = self.friend_service.health_check()

        # Check notification queue size safely
        pending_requests = (
            self._notification_queue.qsize() if self._notification_queue else 0
        )

        return {
            "service_statistics": {
                "total_pending_requests": pending_requests,
                "notification_processor_active": (
                    self._notification_task and not self._notification_task.done()
                ),
                "discord_connected": self.discord_service.is_connected,
                "commands_registered": self._command_tree is not None,
                "friend_requests_enabled": self.config.get(
                    "enable_friend_requests", True
                ),
                "max_friends_per_user": self.config.get("max_friends_per_user", 100),
                "blocked_users_count": len(self.config.get("blocked_users", [])),
                "service_uptime": "active",  # Could be enhanced with actual uptime tracking
            },
            "base_friend_service": base_health,
            "config_overview": {
                "auto_accept_requests": self.config.get("auto_accept_requests", False),
                "log_requests": self.config.get("log_requests", True),
                "request_timeout_hours": self.config.get("request_timeout_hours", 72),
            },
            "timestamp": datetime.now().isoformat(),
        }

    async def handle_webhook_friend_request(
        self, webhook_data: JSONData
    ) -> DiscordFriendResponse:
        """Handle friend requests coming from webhooks with proper validation."""
        try:
            # Validate webhook data type
            if not isinstance(webhook_data, dict):
                return self._create_error_response(
                    "Invalid webhook data format", "webhook_friend_request", 0
                )

            # Validate webhook data
            required_fields = ["user_id", "target_user_id", "action"]
            for field in required_fields:
                if field not in webhook_data:
                    user_id = (
                        int(webhook_data.get("user_id", 0))
                        if isinstance(webhook_data.get("user_id"), (int, str))
                        else 0
                    )
                    return self._create_error_response(
                        f"Missing required field: {field}",
                        "webhook_friend_request",
                        user_id,
                    )

            # Extract and validate user IDs
            user_id_raw = webhook_data["user_id"]
            target_user_id_raw = webhook_data["target_user_id"]
            action_raw = webhook_data["action"]

            if not isinstance(user_id_raw, (int, str)) or not isinstance(
                target_user_id_raw, (int, str)
            ):
                user_id = (
                    int(webhook_data.get("user_id", 0))
                    if isinstance(webhook_data.get("user_id"), (int, str))
                    else 0
                )
                return self._create_error_response(
                    "Invalid user ID format", "webhook_friend_request", user_id
                )

            if not isinstance(action_raw, str):
                user_id = (
                    int(webhook_data.get("user_id", 0))
                    if isinstance(webhook_data.get("user_id"), (int, str))
                    else 0
                )
                return self._create_error_response(
                    "Invalid action format", "webhook_friend_request", user_id
                )

            user_id = int(user_id_raw)
            target_user_id = int(target_user_id_raw)
            action = action_raw

            if action == "add":
                # For webhook processing, just use the friend service directly
                result = await self.friend_service.add_friend(user_id, target_user_id)

                # Queue notification if successful
                if result["success"] and result.get("request_id"):
                    await self._queue_friend_request_notification(
                        user_id, target_user_id, result["request_id"]
                    )

                return result
            else:
                return self._create_error_response(
                    f"Unsupported webhook action: {action}",
                    "webhook_friend_request",
                    user_id,
                )

        except (ValueError, TypeError) as e:
            logger.error(f"Data conversion error handling webhook friend request: {e}")
            user_id = (
                int(webhook_data.get("user_id", 0))
                if isinstance(webhook_data.get("user_id"), (int, str)) and webhook_data
                else 0
            )
            return self._create_error_response(
                f"Invalid data format: {e!s}", "webhook_friend_request", user_id
            )
        except Exception as e:
            logger.error(f"Error handling webhook friend request: {e}", exc_info=True)
            user_id = (
                int(webhook_data.get("user_id", 0))
                if isinstance(webhook_data.get("user_id"), (int, str)) and webhook_data
                else 0
            )
            return self._create_error_response(
                "Failed to process webhook friend request",
                "webhook_friend_request",
                user_id,
            )


# Singleton instance with proper lifecycle management
_discord_friends_service: Optional[DiscordFriendsService] = None


def get_discord_friends_service(
    discord_service: DiscordService,
) -> DiscordFriendsService:
    """Get or create Discord friends service singleton with type safety."""
    global _discord_friends_service
    if _discord_friends_service is None:
        _discord_friends_service = DiscordFriendsService(discord_service)
    return _discord_friends_service


async def initialize_discord_friends_service(
    discord_service: DiscordService,
) -> DiscordFriendsService:
    """Initialize and return Discord friends service."""
    service = get_discord_friends_service(discord_service)
    await service.initialize()
    return service


async def cleanup_discord_friends_service() -> None:
    """Cleanup Discord friends service singleton."""
    global _discord_friends_service
    if _discord_friends_service:
        await _discord_friends_service.cleanup()
        _discord_friends_service = None
