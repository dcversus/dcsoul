"""
Notification Preferences Handler
PRP-014: Smart Notification and Alert System

User interface commands for managing notification preferences,
including quiet hours, channel settings, and frequency controls."""

import logging
import time
from typing import TYPE_CHECKING, Callable

from aiogram.types import Update

if TYPE_CHECKING:
    from aiogram.ext import ContextTypes

    ContextType = ContextTypes.DEFAULT_TYPE

from src.core.models.notification import (
    NotificationChannel,
    NotificationData,
    NotificationPriority,
    NotificationType,
)
from src.core.services.database import AsyncSessionLocal
from src.core.services.notification_engine import NotificationEngine
from src.core.services.redis_service import RedisService
from src.core.services.user_preference_service import UserPreferenceManager

logger = logging.getLogger(__name__)


async def notification_settings_command(update: Update, context: ContextType) -> None:
    """Handle /notification_settings command - Display current notification settings."""
    if not update.effective_user or not update.effective_chat:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    try:
        async with AsyncSessionLocal() as session:
            redis_service = RedisService()
            preference_manager = UserPreferenceManager(session, redis_service)

            # Get user preferences (creates defaults if none exist)
            preferences = await preference_manager.get_user_preferences(user_id)

            # Format response message
            response = "🔔 **Notification Settings**\n\n"
            # Check if notifications are enabled by checking if there are enabled channels and email is enabled
            is_enabled = (
                len(preferences.get_enabled_channels_list()) > 0
                or preferences.email_enabled
            )
            response += f"**Status:** {'✅ Enabled' if is_enabled else '❌ Disabled'}\n"
            response += f"**Preferred Channel:** {preferences.preferred_channel}\n"
            response += f"**Enabled Channels:** {', '.join(ch.value for ch in preferences.get_enabled_channels_list())}\n\n"

            # Quiet hours
            if preferences.quiet_hours_enabled:
                response += f"🌙 **Quiet Hours:** {preferences.quiet_hours_start} - {preferences.quiet_hours_end}\n"
                response += f"**Timezone:** {preferences.timezone}\n\n"
            else:
                response += "🌙 **Quiet Hours:** Disabled\n\n"

            # Rate limiting
            if preferences.max_notifications_per_day:
                response += f"📊 **Daily Limit:** {preferences.max_notifications_per_day} notifications/day\n"
            if preferences.max_notifications_per_hour:
                response += f"📊 **Hourly Limit:** {preferences.max_notifications_per_hour} notifications/hour\n\n"

            # Allowed notification types
            if preferences.enabled_types:
                response += (
                    f"📝 **Allowed Types:** {', '.join(preferences.enabled_types)}\n"
                )
            else:
                response += "📝 **Allowed Types:** All types\n\n"

            response += "💡 *Use /quiet_hours, /notification_channels, or /notification_frequency to manage settings*"

            await context.bot.send_message(
                chat_id=chat_id, text=response, parse_mode="Markdown"
            )

    except Exception as e:
        logger.error(f"Error in notification_settings_command: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Error retrieving notification settings. Please try again.",
        )


async def quiet_hours_command(update: Update, context: ContextType) -> None:
    """Handle /quiet_hours command - Manage quiet hours settings."""
    if not update.effective_user or not update.effective_chat:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    try:
        async with AsyncSessionLocal() as session:
            redis_service = RedisService()
            preference_manager = UserPreferenceManager(session, redis_service)

            # Parse command arguments
            args = context.args if context.args else []

            if not args:
                # Show current status
                preferences = await preference_manager.get_user_preferences(user_id)

                if not preferences:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ No notification preferences found. Use /notification_settings to create them.",
                    )
                    return

                if preferences.quiet_hours_enabled:
                    response = "🌙 **Quiet Hours:** ENABLED\n"
                    response += f"🕐 **Time:** {preferences.quiet_hours_start} - {preferences.quiet_hours_end}\n"
                    response += f"🌍 **Timezone:** {preferences.timezone}\n\n"
                    response += "💡 *Use /quiet_hours disable to turn off quiet hours*"
                    response += "\n*Use /quiet_hours 22:00 08:00 to set custom hours*"
                else:
                    response = "🌙 **Quiet Hours:** DISABLED\n\n"
                    response += "💡 *Use /quiet_hours enable to turn on quiet hours*"
                    response += "\n*Use /quiet_hours 22:00 08:00 to set custom hours*"

                await context.bot.send_message(
                    chat_id=chat_id, text=response, parse_mode="Markdown"
                )
                return

            # Handle different commands
            if args[0].lower() in ["enable", "on"]:
                await preference_manager.update_preferences(
                    user_id, quiet_hours_enabled=True
                )
                await context.bot.send_message(
                    chat_id=chat_id, text="✅ Quiet hours have been enabled."
                )

            elif args[0].lower() in ["disable", "off"]:
                await preference_manager.update_preferences(
                    user_id, quiet_hours_enabled=False
                )
                await context.bot.send_message(
                    chat_id=chat_id, text="✅ Quiet hours have been disabled."
                )

            elif len(args) >= 2:
                # Set custom quiet hours
                start_time = args[0]
                end_time = args[1]

                try:
                    # Validate time format
                    time.fromisoformat(start_time)
                    time.fromisoformat(end_time)

                    await preference_manager.update_preferences(
                        user_id,
                        quiet_hours_enabled=True,
                        quiet_hours_start=start_time,
                        quiet_hours_end=end_time,
                    )

                    response = f"✅ Quiet hours set to {start_time} - {end_time}"
                    await context.bot.send_message(chat_id=chat_id, text=response)

                except ValueError:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ Invalid time format. Use HH:MM format (e.g., 22:00 08:00)",
                    )
            else:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text="❌ Invalid command. Use:\n"
                    "/quiet_hours enable\n"
                    "/quiet_hours disable\n"
                    "/quiet_hours 22:00 08:00",
                )

    except Exception as e:
        logger.error(f"Error in quiet_hours_command: {e}")
        await context.bot.send_message(
            chat_id=chat_id, text="❌ Error updating quiet hours. Please try again."
        )


async def notification_channels_command(update: Update, context: ContextType) -> None:
    """Handle /notification_channels command - Manage notification channel preferences."""
    if not update.effective_user or not update.effective_chat:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    try:
        async with AsyncSessionLocal() as session:
            redis_service = RedisService()
            preference_manager = UserPreferenceManager(session, redis_service)

            # Parse command arguments
            args = context.args if context.args else []

            if not args:
                # Show current channels
                preferences = await preference_manager.get_user_preferences(user_id)

                if not preferences:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ No notification preferences found. Use /notification_settings to create them.",
                    )
                    return

                enabled_channels = preferences.get_enabled_channels_list()
                all_channels = list(NotificationChannel)

                response = "📡 **Notification Channels**\n\n"

                for channel in all_channels:
                    status = "✅" if channel in enabled_channels else "❌"
                    response += f"{status} **{channel.value.upper()}**\n"

                if preferences.preferred_channel:
                    response += f"\n⭐ **Preferred:** {preferences.preferred_channel.value.upper()}"

                response += "\n\n💡 *Commands:*\n"
                response += "/notification_channels add telegram\n"
                response += "/notification_channels remove email\n"
                response += "/notification_channels preferred in_app"

                await context.bot.send_message(
                    chat_id=chat_id, text=response, parse_mode="Markdown"
                )
                return

            # Handle channel management commands
            if len(args) >= 2:
                action = args[0].lower()
                channel_name = args[1].lower()

                # Map channel names to enum values
                channel_map = {
                    "telegram": NotificationChannel.TELEGRAM,
                    "email": NotificationChannel.EMAIL,
                    "in_app": NotificationChannel.IN_APP,
                }

                if channel_name not in channel_map:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ Invalid channel. Available: telegram, email, in_app",
                    )
                    return

                channel = channel_map[channel_name]

                # Get current channels
                current_prefs = await preference_manager.get_user_preferences(user_id)
                current_channels = current_prefs.get_enabled_channels_list()

                if action == "add":
                    # Add channel if not already present
                    if channel not in current_channels:
                        updated_channels = [*current_channels, channel]
                        await preference_manager.update_preferences(
                            user_id, enabled_channels=updated_channels
                        )
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text=f"✅ {channel.value.upper()} channel added to notifications",
                        )
                    else:
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text=f"i️ {channel.value.upper()} channel was already enabled",
                        )

                elif action == "remove":
                    # Remove channel if present
                    if channel in current_channels:
                        updated_channels = [
                            ch for ch in current_channels if ch != channel
                        ]
                        await preference_manager.update_preferences(
                            user_id, enabled_channels=updated_channels
                        )
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text=f"✅ {channel.value.upper()} channel removed from notifications",
                        )
                    else:
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text=f"[INFO] {channel.value.upper()} channel was not enabled",
                        )

                elif action == "preferred":
                    await preference_manager.update_preferences(
                        user_id, preferred_channel=channel
                    )
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=f"✅ {channel.value.upper()} set as preferred channel",
                    )

                else:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ Invalid action. Use: add, remove, or preferred",
                    )
            else:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text="❌ Invalid command. Use:\n"
                    "/notification_channels add <channel>\n"
                    "/notification_channels remove <channel>\n"
                    "/notification_channels preferred <channel>",
                )

    except Exception as e:
        logger.error(f"Error in notification_channels_command: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Error updating notification channels. Please try again.",
        )


async def notification_frequency_command(update: Update, context: ContextType) -> None:
    """Handle /notification_frequency command - Manage notification frequency limits."""
    if not update.effective_user or not update.effective_chat:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    try:
        async with AsyncSessionLocal() as session:
            redis_service = RedisService()
            preference_manager = UserPreferenceManager(session, redis_service)

            # Parse command arguments
            args = context.args if context.args else []

            if not args:
                # Show current frequency settings
                preferences = await preference_manager.get_user_preferences(user_id)

                if not preferences:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text="❌ No notification preferences found. Use /notification_settings to create them.",
                    )
                    return

                response = "📊 **Notification Frequency Limits**\n\n"

                if preferences.max_notifications_per_day:
                    response += f"📅 **Daily Limit:** {preferences.max_notifications_per_day} notifications\n"
                else:
                    response += "📅 **Daily Limit:** No limit\n"

                if preferences.max_notifications_per_hour:
                    response += f"⏰ **Hourly Limit:** {preferences.max_notifications_per_hour} notifications\n"
                else:
                    response += "⏰ **Hourly Limit:** No limit\n"

                response += "\n💡 *Commands:*\n"
                response += "/notification_frequency daily 10\n"
                response += "/notification_frequency hourly 5\n"
                response += "/notification_frequency daily unlimited"

                await context.bot.send_message(
                    chat_id=chat_id, text=response, parse_mode="Markdown"
                )
                return

            # Handle frequency settings
            if len(args) >= 2:
                period = args[0].lower()
                limit_arg = args[1].lower()

                if period not in ["daily", "hourly"]:
                    await context.bot.send_message(
                        chat_id=chat_id, text="❌ Invalid period. Use: daily or hourly"
                    )
                    return

                if limit_arg in ["unlimited", "none", "off"]:
                    limit_value = None
                    limit_text = "unlimited"
                else:
                    try:
                        limit_value = int(limit_arg)
                        if limit_value <= 0:
                            raise ValueError
                        limit_text = str(limit_value)
                    except ValueError:
                        await context.bot.send_message(
                            chat_id=chat_id,
                            text="❌ Invalid limit. Use a positive number or 'unlimited'",
                        )
                        return

                # Update preferences using correct parameter names
                if period == "daily":
                    await preference_manager.update_preferences(
                        user_id, max_notifications_per_day=limit_value
                    )
                    period_text = "daily"
                else:  # hourly
                    await preference_manager.update_preferences(
                        user_id, max_notifications_per_hour=limit_value
                    )
                    period_text = "hourly"

                response = f"✅ {period_text.capitalize()} notification limit set to {limit_text}"
                await context.bot.send_message(chat_id=chat_id, text=response)

            else:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text="❌ Invalid command. Use:\n"
                    "/notification_frequency daily <number or unlimited>\n"
                    "/notification_frequency hourly <number or unlimited>",
                )

    except Exception as e:
        logger.error(f"Error in notification_frequency_command: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Error updating notification frequency. Please try again.",
        )


async def notification_preview_command(update: Update, context: ContextType) -> None:
    """Handle /notification_preview command - Send a test notification."""
    if not update.effective_user or not update.effective_chat:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    try:
        async with AsyncSessionLocal() as session:
            redis_service = RedisService()
            notification_engine = NotificationEngine(session, redis_service)

            # Parse command arguments
            args = context.args if context.args else []

            # Default test notification
            notification_type = NotificationType.INFO
            priority = "normal"
            title = "Test Notification"
            content = "This is a test notification to verify your settings are working correctly! 🎉"

            # Allow customization
            if args:
                if len(args) >= 1:
                    arg_type = args[0].lower()
                    type_map = {
                        "info": NotificationType.INFO,
                        "warning": NotificationType.WARNING,
                        "success": NotificationType.SUCCESS,
                        "urgent": NotificationType.URGENT,
                        "reminder": NotificationType.REMINDER,
                        "achievement": NotificationType.ACHIEVEMENT,
                    }
                    if arg_type in type_map:
                        notification_type = type_map[arg_type]

                if len(args) >= 2:
                    priority = args[1].lower()
                    if priority not in ["urgent", "high", "normal", "low"]:
                        priority = "normal"

                if len(args) >= 3:
                    title = (
                        " ".join(args[2:]).split("|")[0]
                        if "|" in " ".join(args[2:])
                        else " ".join(args[2:])
                    )
                    content = (
                        " ".join(args[2:]).split("|")[1]
                        if "|" in " ".join(args[2:])
                        else content
                    )

            # Map priority string to enum
            priority_map = {
                "urgent": NotificationPriority.URGENT,
                "high": NotificationPriority.HIGH,
                "normal": NotificationPriority.NORMAL,
                "low": NotificationPriority.LOW,
            }
            priority_enum = priority_map.get(priority, NotificationPriority.NORMAL)

            # Create and send test notification
            notification_data = NotificationData(
                user_id=user_id,
                type=notification_type,
                title=title,
                content=content,
                priority=priority_enum,
                notification_metadata={"is_test": True, "triggered_by_command": True},
            )

            # Send the notification
            await notification_engine.send_notification(notification_data)

            # Confirmation message
            response = "📤 **Test notification sent!**\n\n"
            response += f"**Type:** {notification_type.value}\n"
            response += f"**Priority:** {priority}\n"
            response += f"**Title:** {title}\n\n"
            response += "💡 *Check your notification channels to see if it was delivered correctly*"

            await context.bot.send_message(
                chat_id=chat_id, text=response, parse_mode="Markdown"
            )

    except Exception as e:
        logger.error(f"Error in notification_preview_command: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Error sending test notification. Please try again.",
        )


# Command handlers mapping
NOTIFICATION_PREFERENCE_COMMANDS = {
    "notification_settings": notification_settings_command,
    "quiet_hours": quiet_hours_command,
    "notification_channels": notification_channels_command,
    "notification_frequency": notification_frequency_command,
    "notification_preview": notification_preview_command,
}


def register_notification_handlers(
    handlers: dict[str, Callable[[Update, ContextType], None]],
) -> None:
    """Register notification preference command handlers.

    Args:
        handlers: Dictionary to add handlers to
    """
    handlers.update(NOTIFICATION_PREFERENCE_COMMANDS)
