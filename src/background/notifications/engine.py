"""
Notification Engine - Smart Notification and Alert System
PRP-014: Smart Notification and Alert System

Intelligent notification delivery system with multi-channel support,
user preferences, and smart scheduling capabilities.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from enum import Enum
from typing import TYPE_CHECKING, Any, Optional, Union

from src.core.services.messenger_service import (
    MessageType,
    RichContent,
    get_messenger_service,
)
from src.core.services.notification_analytics import NotificationAnalyticsService
from src.infrastructure.cache.redis_service import RedisService

if TYPE_CHECKING:
    from src.core.types.base_types import JSONValue
else:
    JSONValue = Any

# Type definition for content statistics
ContentStatsDict = dict[str, dict[str, Union[int, float]]]

logger = logging.getLogger(__name__)


class NotificationPriority(Enum):
    """Notification priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class NotificationType(Enum):
    """Types of notifications."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"
    REMINDER = "reminder"
    PROMOTION = "promotion"
    SYSTEM = "system"


class DeliveryChannel(Enum):
    """Available delivery channels."""

    TELEGRAM = "telegram"
    DISCORD = "discord"
    EMAIL = "email"  # Future implementation
    SMS = "sms"  # Future implementation


class NotificationStatus(Enum):
    """Notification delivery status."""

    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Notification:
    """Notification object with all necessary metadata."""

    def __init__(
        self,
        id: str,
        user_id: int,
        title: str,
        content: str,
        notification_type: NotificationType,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        channels: Union[list[DeliveryChannel], None] = None,
        scheduled_at: Union[datetime, None] = None,
        expires_at: Union[datetime, None] = None,
        metadata: Union[dict, None] = None,
        retry_count: int = 0,
        max_retries: int = 3,
        status: NotificationStatus = NotificationStatus.PENDING,
        created_at: Union[datetime, None] = None,
    ):
        self.id = id
        self.user_id = user_id
        self.title = title
        self.content = content
        self.notification_type = notification_type
        self.priority = priority
        self.channels = channels or [DeliveryChannel.TELEGRAM]
        self.scheduled_at = scheduled_at or datetime.utcnow()
        self.expires_at = expires_at
        self.metadata = metadata or {}
        self.retry_count = retry_count
        self.max_retries = max_retries
        self.status = status
        self.created_at = created_at or datetime.utcnow()
        self.delivered_at: Union[datetime, None] = None
        self.read_at: Union[datetime, None] = None
        self.failed_reason: Union[str, None] = None
        self.delivery_attempts: list[dict[str, JSONValue]] = []


class UserNotificationPreferences:
    """User-specific notification preferences."""

    def __init__(
        self,
        user_id: int,
        enabled_channels: set[DeliveryChannel],
        quiet_hours: Union[dict, None] = None,  # {"start": 22, "end": 8}
        minimum_priority: NotificationPriority = NotificationPriority.LOW,
        disabled_types: Optional[set[NotificationType]] = None,
        max_notifications_per_hour: int = 10,
        max_notifications_per_day: int = 50,
    ):
        self.user_id = user_id
        self.enabled_channels = enabled_channels
        self.quiet_hours = quiet_hours
        self.minimum_priority = minimum_priority
        self.disabled_types = disabled_types or set()
        self.max_notifications_per_hour = max_notifications_per_hour
        self.max_notifications_per_day = max_notifications_per_day


class NotificationEngine:
    """
    Core notification engine for intelligent message delivery.

    Features:
    - Multi-channel delivery (Telegram, Discord)
    - User preference management
    - Smart scheduling and rate limiting
    - Retry mechanisms with exponential backoff
    - Quiet hours and do-not-disturb
    - Analytics and tracking
    """

    def __init__(
        self,
        redis_service: RedisService,
        analytics_service: Union[NotificationAnalyticsService, None] = None,
    ):
        """Initialize notification engine."""
        self.redis = redis_service
        self.analytics = analytics_service

        # Messenger services
        self.messenger_services = {
            DeliveryChannel.TELEGRAM: get_messenger_service("telegram"),
            DeliveryChannel.DISCORD: get_messenger_service("discord"),
        }

        # Configuration
        self.default_retry_delay = 60  # seconds
        self.max_retry_delay = 3600  # 1 hour
        self.batch_size = 100  # Process notifications in batches
        self.processing_interval = 30  # seconds

        # Runtime state
        self._processing = False
        self._user_preferences: dict[int, UserNotificationPreferences] = {}
        self._rate_limits: dict[str, list[datetime]] = {}

    async def send_notification(
        self,
        user_id: int,
        title: str,
        content: str,
        notification_type: NotificationType = NotificationType.INFO,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        channels: Union[list[DeliveryChannel], None] = None,
        scheduled_at: Union[datetime, None] = None,
        metadata: Union[dict, None] = None,
    ) -> str:
        """
        Queue a notification for delivery.

        Args:
            user_id: Target user ID
            title: Notification title
            content: Notification content
            notification_type: Type of notification
            priority: Priority level
            channels: Delivery channels to use
            scheduled_at: When to send the notification
            metadata: Additional metadata

        Returns:
            Notification ID
        """
        try:
            # Generate unique notification ID
            notification_id = f"notif_{user_id}_{datetime.utcnow().timestamp()}"

            # Create notification object
            notification = Notification(
                id=notification_id,
                user_id=user_id,
                title=title,
                content=content,
                notification_type=notification_type,
                priority=priority,
                channels=channels,
                scheduled_at=scheduled_at,
                metadata=metadata,
            )

            # Store notification in Redis
            await self._store_notification(notification)

            # Track analytics
            if self.analytics:
                await self.analytics.track_notification_event(
                    int(notification_id.split("_")[1]),  # Extract numeric ID
                    "queued",
                    user_id,
                    {
                        "type": notification_type.value,
                        "priority": priority.value,
                        "channels": ",".join(ch.value for ch in notification.channels),
                    },
                )

            logger.info(f"Notification {notification_id} queued for user {user_id}")
            return notification_id

        except Exception as e:
            logger.error(f"Failed to queue notification: {e}")
            raise

    async def process_pending_notifications(self) -> int:
        """
        Process all pending notifications.

        Returns:
            Number of notifications processed
        """
        if self._processing:
            logger.warning("Notification processing already in progress")
            return 0

        self._processing = True
        processed_count = 0

        try:
            # Get pending notifications
            pending_notifications = await self._get_pending_notifications()

            if not pending_notifications:
                return 0

            logger.info(
                f"Processing {len(pending_notifications)} pending notifications"
            )

            # Process notifications in batches
            for i in range(0, len(pending_notifications), self.batch_size):
                batch = pending_notifications[i : i + self.batch_size]
                batch_results = await asyncio.gather(
                    *[
                        self._process_notification(notification)
                        for notification in batch
                    ],
                    return_exceptions=True,
                )

                # Count successful processing
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"Error processing notification: {result}")
                    else:
                        processed_count += 1

                # Small delay between batches
                if i + self.batch_size < len(pending_notifications):
                    await asyncio.sleep(1)

            logger.info(f"Processed {processed_count} notifications successfully")
            return processed_count

        except Exception as e:
            logger.error(f"Error in notification processing: {e}")
            return processed_count
        finally:
            self._processing = False

    async def _process_notification(self, notification: Notification) -> bool:
        """Process a single notification."""
        try:
            # Check if notification should be processed now
            if notification.scheduled_at > datetime.utcnow():
                return False

            # Check if notification has expired
            if notification.expires_at and notification.expires_at < datetime.utcnow():
                notification.status = NotificationStatus.CANCELLED
                await self._update_notification(notification)
                return False

            # Get user preferences
            user_prefs = await self._get_user_preferences(notification.user_id)

            # Check if notification should be delivered
            if not self._should_deliver_notification(notification, user_prefs):
                return False

            # Deliver through all enabled channels
            delivery_results = []
            for channel in notification.channels:
                if channel in user_prefs.enabled_channels:
                    result = await self._deliver_via_channel(notification, channel)
                    delivery_results.append(result)

            # Update notification status based on delivery results
            if any(result for result in delivery_results):
                notification.status = NotificationStatus.SENT
                notification.delivered_at = datetime.utcnow()
                await self._update_notification(notification)
                return True
            else:
                # All channels failed, schedule retry if applicable
                return await self._handle_delivery_failure(notification)

        except Exception as e:
            logger.error(f"Error processing notification {notification.id}: {e}")
            notification.failed_reason = str(e)
            return await self._handle_delivery_failure(notification)

    def _should_deliver_notification(
        self, notification: Notification, user_prefs: UserNotificationPreferences
    ) -> bool:
        """Check if notification should be delivered based on user preferences."""
        # Check minimum priority
        priority_levels = {
            NotificationPriority.LOW: 0,
            NotificationPriority.MEDIUM: 1,
            NotificationPriority.HIGH: 2,
            NotificationPriority.URGENT: 3,
        }

        if (
            priority_levels[notification.priority]
            < priority_levels[user_prefs.minimum_priority]
        ):
            return False

        # Check disabled types
        if notification.notification_type in user_prefs.disabled_types:
            return False

        # Check quiet hours (skip urgent notifications)
        if (
            user_prefs.quiet_hours
            and notification.priority != NotificationPriority.URGENT
        ):
            current_hour = datetime.now().hour
            quiet_start = user_prefs.quiet_hours.get("start", 22)
            quiet_end = user_prefs.quiet_hours.get("end", 8)

            if quiet_start > quiet_end:
                # Quiet hours span midnight (e.g., 22:00 to 08:00)
                if current_hour >= quiet_start or current_hour < quiet_end:
                    return False
            else:
                # Normal quiet hours (e.g., 01:00 to 06:00)
                if quiet_start <= current_hour < quiet_end:
                    return False

        # Check rate limits
        return self._check_rate_limits(notification.user_id, user_prefs)

    def _check_rate_limits(
        self, user_id: int, user_prefs: UserNotificationPreferences
    ) -> bool:
        """Check if user has exceeded rate limits."""
        now = datetime.utcnow()
        user_key = f"user_rate_{user_id}"

        if user_key not in self._rate_limits:
            self._rate_limits[user_key] = []

        # Clean old entries
        self._rate_limits[user_key] = [
            timestamp
            for timestamp in self._rate_limits[user_key]
            if now - timestamp < timedelta(hours=24)
        ]

        # Check daily limit
        if len(self._rate_limits[user_key]) >= user_prefs.max_notifications_per_day:
            return False

        # Check hourly limit
        hour_ago = now - timedelta(hours=1)
        hourly_count = sum(
            1 for timestamp in self._rate_limits[user_key] if timestamp > hour_ago
        )

        if hourly_count >= user_prefs.max_notifications_per_hour:
            return False

        # Add current notification to rate limit tracking
        self._rate_limits[user_key].append(now)
        return True

    async def _deliver_via_channel(
        self, notification: Notification, channel: DeliveryChannel
    ) -> bool:
        """Deliver notification via specific channel."""
        try:
            messenger = self.messenger_services.get(channel)
            if not messenger:
                logger.warning(f"Messenger service not available for channel {channel}")
                return False

            # Format content for the channel
            rich_content = self._format_content_for_channel(notification, channel)

            # Track delivery attempt
            delivery_attempt = {
                "channel": channel.value,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "attempted",
            }

            # Send message
            result = await messenger.send_message(notification.user_id, rich_content)

            # Update delivery attempt
            status = result.get("status", "unknown")
            message_id = result.get("message_id")
            error = result.get("error")

            delivery_attempt.update(
                {
                    "status": status,
                    "message_id": str(message_id) if message_id is not None else "",
                    "error": str(error) if error is not None else "",
                }
            )

            # Type check for delivery_attempt to match JSONValue
            delivery_attempt_typed: dict[str, JSONValue] = dict(delivery_attempt)
            notification.delivery_attempts.append(delivery_attempt_typed)

            # Track analytics
            if self.analytics:
                await self.analytics.track_notification_event(
                    int(notification.id.split("_")[1]),  # Extract numeric ID
                    "delivery_attempt",
                    notification.user_id,
                    {
                        "channel": channel.value,
                        "status": status,
                        "success": status == "success",
                    },
                )

            return result.get("status") == "success"

        except Exception as e:
            logger.error(
                f"Error delivering notification {notification.id} via {channel}: {e}"
            )
            return False

    def _format_content_for_channel(
        self, notification: Notification, channel: DeliveryChannel
    ) -> RichContent:
        """Format notification content for specific channel."""
        _ = channel  # Unused parameter - kept for interface compatibility
        # Format message with title and content
        message = f"*{notification.title}*\n\n{notification.content}"

        # Add priority indicator
        priority_indicators = {
            NotificationPriority.LOW: "[LOW]",
            NotificationPriority.MEDIUM: "[MEDIUM]",
            NotificationPriority.HIGH: "[HIGH]",
            NotificationPriority.URGENT: "[URGENT]",
        }

        indicator = priority_indicators.get(notification.priority, "")
        if indicator:
            message = f"{indicator} {message}"

        # Add type indicator
        type_indicators = {
            NotificationType.INFO: "[INFO]",
            NotificationType.WARNING: "[WARNING]",
            NotificationType.ERROR: "[ERROR]",
            NotificationType.SUCCESS: "[SUCCESS]",
            NotificationType.REMINDER: "[REMINDER]",
            NotificationType.PROMOTION: "[PROMO]",
            NotificationType.SYSTEM: "[SYSTEM]",
        }

        type_indicator = type_indicators.get(notification.notification_type, "")
        if type_indicator:
            message = f"{type_indicator} {message}"

        return RichContent(
            content=message,
            message_type=MessageType.MARKDOWN,
            parse_mode="Markdown",
            disable_notification=notification.priority == NotificationPriority.LOW,
        )

    async def _handle_delivery_failure(self, notification: Notification) -> bool:
        """Handle notification delivery failure."""
        notification.retry_count += 1

        if notification.retry_count >= notification.max_retries:
            notification.status = NotificationStatus.FAILED
            notification.failed_reason = (
                f"Max retries ({notification.max_retries}) exceeded"
            )
            await self._update_notification(notification)
            return False

        # Calculate retry delay with exponential backoff
        retry_delay = min(
            self.default_retry_delay * (2 ** (notification.retry_count - 1)),
            self.max_retry_delay,
        )

        notification.scheduled_at = datetime.utcnow() + timedelta(seconds=retry_delay)
        await self._update_notification(notification)

        logger.info(
            "Scheduling retry for notification %s in %d seconds (attempt %d/%d)",
            notification.id,
            retry_delay,
            notification.retry_count,
            notification.max_retries,
        )

        return False

    async def _get_user_preferences(self, user_id: int) -> UserNotificationPreferences:
        """Get user notification preferences."""
        if user_id in self._user_preferences:
            return self._user_preferences[user_id]

        # Load from Redis or create default
        cache_key = f"user_prefs:{user_id}"
        prefs_data = await self.redis.get_json(cache_key)

        if prefs_data:
            preferences = UserNotificationPreferences(
                user_id=user_id,
                enabled_channels={
                    DeliveryChannel(ch) for ch in prefs_data["enabled_channels"]
                },
                quiet_hours=prefs_data.get("quiet_hours"),
                minimum_priority=NotificationPriority(
                    prefs_data.get("minimum_priority", "medium")
                ),
                disabled_types={
                    NotificationType(t) for t in prefs_data.get("disabled_types", [])
                },
                max_notifications_per_hour=prefs_data.get(
                    "max_notifications_per_hour", 10
                ),
                max_notifications_per_day=prefs_data.get(
                    "max_notifications_per_day", 50
                ),
            )
        else:
            # Default preferences
            preferences = UserNotificationPreferences(
                user_id=user_id,
                enabled_channels={DeliveryChannel.TELEGRAM},
                quiet_hours={"start": 22, "end": 8},
                minimum_priority=NotificationPriority.LOW,
                disabled_types=set(),
                max_notifications_per_hour=10,
                max_notifications_per_day=50,
            )

        self._user_preferences[user_id] = preferences
        return preferences

    async def _store_notification(self, notification: Notification) -> None:
        """Store notification in Redis."""
        notification_data = {
            "id": notification.id,
            "user_id": notification.user_id,
            "title": notification.title,
            "content": notification.content,
            "type": notification.notification_type.value,
            "priority": notification.priority.value,
            "channels": [ch.value for ch in notification.channels],
            "scheduled_at": notification.scheduled_at.isoformat(),
            "expires_at": notification.expires_at.isoformat()
            if notification.expires_at
            else None,
            "metadata": notification.metadata,
            "retry_count": notification.retry_count,
            "max_retries": notification.max_retries,
            "status": notification.status.value,
            "created_at": notification.created_at.isoformat(),
        }

        # Store in pending notifications set
        await self.redis.lpush("notifications:pending", json.dumps(notification_data))

        # Also store individual notification for lookup
        await self.redis.set_json(
            f"notification:{notification.id}", notification_data, expire=86400
        )

    async def _update_notification(self, notification: Notification) -> None:
        """Update notification in Redis."""
        notification_data = {
            "status": notification.status.value,
            "delivered_at": notification.delivered_at.isoformat()
            if notification.delivered_at
            else None,
            "read_at": notification.read_at.isoformat()
            if notification.read_at
            else None,
            "failed_reason": notification.failed_reason,
            "retry_count": notification.retry_count,
            "scheduled_at": notification.scheduled_at.isoformat(),
            "delivery_attempts": notification.delivery_attempts,
        }

        await self.redis.set_json(
            f"notification:{notification.id}", notification_data, expire=86400
        )

    async def _get_pending_notifications(self) -> list[Notification]:
        """Get all pending notifications scheduled for now or earlier."""
        try:
            # Get all pending notifications from Redis
            pending_data = await self.redis.lrange("notifications:pending", 0, -1)
            notifications = []

            now = datetime.utcnow()

            # Process all data with validation function to avoid try-except in loop
            def parse_notification_data(data: str) -> Union[dict, None]:
                """Parse notification JSON data, return None if invalid."""
                try:
                    return json.loads(data)
                except (json.JSONDecodeError, ValueError, KeyError) as e:
                    logger.error(f"Error parsing notification JSON: {e}")
                    return None

            # Parse all notification data
            valid_notification_dicts = [
                parse_notification_data(data) for data in pending_data
            ]
            # Filter out None values from failed parses
            valid_notification_dicts = [
                nd for nd in valid_notification_dicts if nd is not None
            ]

            # Now process valid notification data
            for notification_dict in valid_notification_dicts:
                scheduled_at = datetime.fromisoformat(notification_dict["scheduled_at"])

                # Include notifications ready to be sent
                if scheduled_at <= now:
                    notification = Notification(
                        id=notification_dict["id"],
                        user_id=notification_dict["user_id"],
                        title=notification_dict["title"],
                        content=notification_dict["content"],
                        notification_type=NotificationType(notification_dict["type"]),
                        priority=NotificationPriority(notification_dict["priority"]),
                        channels=[
                            DeliveryChannel(ch) for ch in notification_dict["channels"]
                        ],
                        scheduled_at=scheduled_at,
                        expires_at=datetime.fromisoformat(
                            notification_dict["expires_at"]
                        )
                        if notification_dict["expires_at"]
                        else None,
                        metadata=notification_dict.get("metadata", {}),
                        retry_count=notification_dict["retry_count"],
                        max_retries=notification_dict["max_retries"],
                        status=NotificationStatus(notification_dict["status"]),
                        created_at=datetime.fromisoformat(
                            notification_dict["created_at"]
                        ),
                    )
                    notifications.append(notification)

            return notifications

        except Exception as e:
            logger.error(f"Error getting pending notifications: {e}")
            return []

    async def get_notification_status(self, notification_id: str) -> Union[dict, None]:
        """Get the status of a specific notification."""
        try:
            return await self.redis.get_json(f"notification:{notification_id}")
        except Exception as e:
            logger.error(f"Error getting notification status: {e}")
            return None

    async def mark_notification_as_read(
        self, notification_id: str, user_id: int
    ) -> bool:
        """Mark a notification as read."""
        try:
            # Verify user ownership
            data = await self.redis.get_json(f"notification:{notification_id}")
            if not data or data.get("user_id") != user_id:
                return False

            # Update read status
            data["read_at"] = datetime.utcnow().isoformat()
            await self.redis.set_json(
                f"notification:{notification_id}", data, expire=86400
            )

            # Track analytics
            if self.analytics:
                await self.analytics.track_notification_event(
                    int(notification_id.split("_")[1]),  # Extract numeric ID
                    "read",
                    user_id,
                )

            return True

        except Exception as e:
            logger.error(f"Error marking notification as read: {e}")
            return False


# Global engine instance
notification_engine: Union[NotificationEngine, None] = None


def get_notification_engine(
    redis_service: RedisService,
    analytics_service: Union[NotificationAnalyticsService, None] = None,
) -> NotificationEngine:
    """Get or create the notification engine instance."""
    global notification_engine
    if notification_engine is None:
        notification_engine = NotificationEngine(redis_service, analytics_service)
    return notification_engine
