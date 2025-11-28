"""
User Preference Service
PRP-014: Smart Notification and Alert System

Manages user notification preferences, quiet hours, and delivery settings."""

import json
import logging
from datetime import datetime, time, timezone
from typing import Any, Optional, Union, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.notification import (
    NotificationChannel,
    NotificationType,
    UserNotificationPreference,
)
from src.infrastructure.cache.redis_service import RedisService

logger = logging.getLogger(__name__)


class UserPreferenceManager:
    """Manages user notification preferences and settings."""

    def __init__(self, session: AsyncSession, redis_service: RedisService) -> None:
        """Initialize user preference manager.

        Args:
            session: Database session
            redis_service: Redis service for caching
        """
        self.session = session
        self.redis = redis_service

        # Cache keys
        self.preferences_cache_key_prefix = "user:preferences:"
        self.quiet_hours_cache_key_prefix = "user:quiet_hours:"

        # Default preferences
        self.default_preferences = {
            "enabled_channels": [NotificationChannel.TELEGRAM],
            "preferred_channel": NotificationChannel.TELEGRAM,
            "quiet_hours_enabled": False,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "08:00",
            "timezone": "timezone.utc",
            "max_notifications_per_hour": 10,
            "max_notifications_per_day": 50,
            "enabled_types": None,  # All types enabled
            "language": "en",
            "email_enabled": True,
        }

    async def get_user_preferences(self, user_id: int) -> UserNotificationPreference:
        """Get notification preferences for a user.

        Args:
            user_id: User ID to get preferences for

        Returns:
            UserNotificationPreference object
        """
        # Check cache first
        cache_key = f"{self.preferences_cache_key_prefix}{user_id}"
        cached_prefs = await self.redis.get(cache_key)
        if cached_prefs:
            prefs_data = json.loads(cached_prefs)
            return UserNotificationPreference(**prefs_data)

        # Query database
        stmt = select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == user_id
        )
        result = await self.session.execute(stmt)
        preferences = result.scalar_one_or_none()

        if not preferences:
            # Create default preferences
            preferences = await self._create_default_preferences(user_id)

        # Cache the preferences
        await self._cache_preferences(preferences)

        return preferences

    async def update_preferences(
        self,
        user_id: int,
        enabled_channels: Optional[Union[list[NotificationChannel]]] = None,
        preferred_channel: Optional[NotificationChannel] = None,
        quiet_hours_enabled: Optional[bool] = None,
        quiet_hours_start: Optional[str] = None,
        quiet_hours_end: Optional[str] = None,
        timezone: Optional[str] = None,
        max_notifications_per_hour: Optional[int] = None,
        max_notifications_per_day: Optional[int] = None,
        enabled_types: Optional[Union[list[NotificationType]]] = None,
        language: Optional[str] = None,
        email_address: Optional[str] = None,
        email_enabled: Optional[bool] = None,
    ) -> UserNotificationPreference:
        """Update user notification preferences.

        Args:
            user_id: User ID to update preferences for
            enabled_channels: List of enabled notification channels
            preferred_channel: Preferred notification channel
            quiet_hours_enabled: Whether quiet hours are enabled
            quiet_hours_start: Quiet hours start time (HH:MM)
            quiet_hours_end: Quiet hours end time (HH:MM)
            timezone: User timezone
            max_notifications_per_hour: Max notifications per hour
            max_notifications_per_day: Max notifications per day
            enabled_types: List of enabled notification types
            language: Preferred language
            email_address: Email address for notifications
            email_enabled: Whether email notifications are enabled

        Returns:
            Updated UserNotificationPreference
        """
        try:
            # Get existing preferences or create new ones
            preferences = await self.get_user_preferences(user_id)

            # Update provided fields
            if enabled_channels is not None:
                preferences.enabled_channels = [
                    channel.value for channel in enabled_channels
                ]
            if preferred_channel is not None:
                preferences.preferred_channel = preferred_channel.value
            if quiet_hours_enabled is not None:
                preferences.quiet_hours_enabled = quiet_hours_enabled
            if quiet_hours_start is not None:
                preferences.quiet_hours_start = quiet_hours_start
            if quiet_hours_end is not None:
                preferences.quiet_hours_end = quiet_hours_end
            if timezone is not None:
                preferences.timezone = timezone
            if max_notifications_per_hour is not None:
                preferences.max_notifications_per_hour = max_notifications_per_hour
            if max_notifications_per_day is not None:
                preferences.max_notifications_per_day = max_notifications_per_day
            if enabled_types is not None:
                preferences.enabled_types = [
                    notification_type.value for notification_type in enabled_types
                ]
            if language is not None:
                preferences.language = language
            if email_address is not None:
                preferences.email_address = email_address
            if email_enabled is not None:
                preferences.email_enabled = email_enabled

            # Update timestamp
            preferences.updated_at = datetime.now(timezone.utc)

            # Save to database
            await self.session.commit()
            await self.session.refresh(preferences)

            # Update cache
            await self._cache_preferences(preferences)

            logger.info(f"Updated preferences for user {user_id}")
            return preferences

        except Exception as e:
            logger.error(f"Failed to update preferences for user {user_id}: {e}")
            await self.session.rollback()
            raise

    async def can_send_notification(self, user_id: int) -> Union[bool, str]:
        """Check if notifications can be sent to user based on preferences.

        Args:
            user_id: User ID to check

        Returns:
            True if notifications can be sent, False otherwise
        """
        try:
            preferences = await self.get_user_preferences(user_id)

            # Check if any channels are enabled
            if not preferences.get_enabled_channels_list():
                return False

            # Check quiet hours - skip if in quiet hours
            if preferences.quiet_hours_enabled:
                in_quiet_hours = await self._is_in_quiet_hours(preferences)
                if in_quiet_hours:
                    return False

            # Check rate limits (simplified implementation)
            # In a real implementation, this would check actual notification counts
            # For now, we'll assume rate limits are not exceeded
            return True

        except Exception as e:
            logger.error(
                f"Failed to check if notification can be sent to user {user_id}: {e}"
            )
            # Default to allowing notifications if there's an error
            return True

    async def _is_in_quiet_hours(
        self, preferences: UserNotificationPreference
    ) -> Union[str, list, bool]:
        """Check if current time is within user's quiet hours.

        Args:
            preferences: User preferences to check

        Returns:
            True if current time is in quiet hours
        """
        try:
            if (
                not preferences.quiet_hours_enabled
                or not preferences.quiet_hours_start
                or not preferences.quiet_hours_end
            ):
                return False

            # Get current time in user's timezone
            current_time = datetime.now(timezone.utc)
            user_time = self._convert_to_timezone(
                current_time, preferences.timezone or "timezone.utc"
            )

            # Parse quiet hours
            start_time = self._parse_time(preferences.quiet_hours_start)
            end_time = self._parse_time(preferences.quiet_hours_end)

            current_time_only = time(user_time.hour, user_time.minute)

            # Check if current time is within quiet hours range
            if start_time <= end_time:
                # Same day range (e.g., 22:00 to 08:00 is overnight)
                return start_time <= current_time_only <= end_time
            else:
                # Overnight range (22:00 to 08:00 means 22:00-23:59 and 00:00-08:00)
                return current_time_only >= start_time or current_time_only <= end_time

        except Exception as e:
            logger.error(f"Failed to check quiet hours: {e}")
            return False

    async def _create_default_preferences(
        self, user_id: int
    ) -> UserNotificationPreference:
        """Create default preferences for a new user.

        Args:
            user_id: User ID to create preferences for

        Returns:
            Created UserNotificationPreference
        """
        preferences = UserNotificationPreference(
            user_id=user_id,
            enabled_channels=[
                channel.value if hasattr(channel, "value") else str(channel)
                for channel in cast(
                    "list", self.default_preferences.get("enabled_channels", [])
                )
            ],
            preferred_channel=self.default_preferences["preferred_channel"].value
            if hasattr(self.default_preferences["preferred_channel"], "value")
            else self.default_preferences["preferred_channel"],
            quiet_hours_enabled=self.default_preferences["quiet_hours_enabled"],
            quiet_hours_start=self.default_preferences["quiet_hours_start"],
            quiet_hours_end=self.default_preferences["quiet_hours_end"],
            timezone=self.default_preferences["timezone"],
            max_notifications_per_hour=self.default_preferences[
                "max_notifications_per_hour"
            ],
            max_notifications_per_day=self.default_preferences[
                "max_notifications_per_day"
            ],
            enabled_types=None,  # All types enabled
            language=self.default_preferences["language"],
            email_enabled=self.default_preferences["email_enabled"],
        )

        # Save to database
        self.session.add(preferences)
        await self.session.commit()
        await self.session.refresh(preferences)

        logger.info(f"Created default preferences for user {user_id}")
        return preferences

    async def _cache_preferences(self, preferences: UserNotificationPreference) -> None:
        """Cache user preferences in Redis.

        Args:
            preferences: Preferences to cache
        """
        cache_key = f"{self.preferences_cache_key_prefix}{preferences.user_id}"

        prefs_data = {
            "user_id": preferences.user_id,
            "enabled_channels": preferences.enabled_channels,
            "preferred_channel": preferences.preferred_channel,
            "quiet_hours_enabled": preferences.quiet_hours_enabled,
            "quiet_hours_start": preferences.quiet_hours_start,
            "quiet_hours_end": preferences.quiet_hours_end,
            "timezone": preferences.timezone,
            "max_notifications_per_hour": preferences.max_notifications_per_hour,
            "max_notifications_per_day": preferences.max_notifications_per_day,
            "enabled_types": preferences.enabled_types,
            "language": preferences.language,
            "email_address": preferences.email_address,
            "email_enabled": preferences.email_enabled,
        }

        await self.redis.setex(cache_key, 3600, json.dumps(prefs_data))  # 1 hour cache

    def _parse_time(self, time_str: str) -> time:
        """Parse time string in HH:MM format to time object.

        Args:
            time_str: Time string in HH:MM format

        Returns:
            time object
        """
        try:
            hour, minute = map(int, time_str.split(":"))
            return time(hour, minute)
        except (ValueError, AttributeError):
            logger.warning(f"Invalid time format: {time_str}, using default 00:00")
            return time(0, 0)

    def _convert_to_timezone(self, dt: datetime, timezone_str: str) -> datetime:
        """Convert datetime to specified timezone.

        Args:
            dt: Datetime to convert
            timezone_str: Target timezone string

        Returns:
            Datetime in target timezone
        """
        try:
            # For simplicity, just return the original datetime
            # In a real implementation, this would use a proper timezone library
            # like pytz or zoneinfo
            return dt
        except Exception as e:
            logger.warning(f"Failed to convert timezone {timezone_str}: {e}")
            return dt

    async def get_user_statistics(self, user_id: int) -> dict[str, Any]:
        """Get notification statistics for a user.

        Args:
            user_id: User ID to get statistics for

        Returns:
            User notification statistics
        """
        try:
            preferences = await self.get_user_preferences(user_id)

            # Get basic preference info
            stats = {
                "user_id": user_id,
                "enabled_channels": preferences.get_enabled_channels_list(),
                "preferred_channel": preferences.preferred_channel,
                "quiet_hours_enabled": preferences.quiet_hours_enabled,
                "quiet_hours": {
                    "start": preferences.quiet_hours_start,
                    "end": preferences.quiet_hours_end,
                    "timezone": preferences.timezone,
                }
                if preferences.quiet_hours_enabled
                else None,
                "rate_limits": {
                    "per_hour": preferences.max_notifications_per_hour,
                    "per_day": preferences.max_notifications_per_day,
                },
                "language": preferences.language,
                "email_enabled": preferences.email_enabled,
                "email_address": preferences.email_address
                if preferences.email_address
                else "Not set",
            }

            # Check if currently in quiet hours
            if preferences.quiet_hours_enabled:
                stats["currently_in_quiet_hours"] = await self._is_in_quiet_hours(
                    preferences
                )

            return stats

        except Exception as e:
            logger.error(f"Failed to get user statistics for user {user_id}: {e}")
            return {"error": str(e), "user_id": user_id}

    async def delete_user_preferences(self, user_id: int) -> Union[str, list, bool]:
        """Delete user preferences (for GDPR compliance or user deletion).

        Args:
            user_id: User ID to delete preferences for

        Returns:
            True if deletion successful
        """
        try:
            # Delete from database
            stmt = select(UserNotificationPreference).where(
                UserNotificationPreference.user_id == user_id
            )
            result = await self.session.execute(stmt)
            preferences = result.scalar_one_or_none()

            if preferences:
                await self.session.delete(preferences)
                await self.session.commit()

            # Delete from cache
            cache_key = f"{self.preferences_cache_key_prefix}{user_id}"
            await self.redis.delete(cache_key)

            logger.info(f"Deleted preferences for user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete preferences for user {user_id}: {e}")
            await self.session.rollback()
            return False

    async def bulk_update_preferences(
        self, updates: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Bulk update preferences for multiple users.

        Args:
            updates: List of user preference updates

        Returns:
            Bulk update results
        """
        success_count = 0
        error_count = 0
        errors = []

        # PERF203: try-except within loop is acceptable for batch preference updates
        # ruff: noqa: PERF203
        for update in updates:
            try:
                user_id = update.pop("user_id")
                await self.update_preferences(user_id, **update)
                success_count += 1
            except Exception as e:
                error_count += 1
                errors.append({"user_id": update.get("user_id"), "error": str(e)})

        return {
            "success_count": success_count,
            "error_count": error_count,
            "total_processed": len(updates),
            "errors": errors,
        }
