import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional, Union

from sqlalchemy import and_, desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.notification import (
    DeliveryLog,
    DeliveryStatus,
    Notification,
    NotificationData,
    NotificationHistory,
    NotificationPriority,
    UserNotificationPreference,
)
from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

"""
Notification Engine Service
PRP-014: Smart Notification and Alert System

Core notification system with intelligent scheduling, priority management,
and delivery coordination."""

logger = logging.getLogger(__name__)


# For Python 3.9 compatibility

try:
    # from src.observability.analytics.service import analytics  # TEMPORARILY DISABLED

    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False
    analytics = None


class NotificationEngine:
    """Core notification engine with intelligent scheduling and priority management."""

    def __init__(self, session: AsyncSession, redis_service: RedisService) -> None:
        """Initialize notification engine.

        Args:
            session: Database session
            redis_service: Redis service for caching and queuing
        """
        self.session = session
        self.redis = redis_service

        # Queue keys
        self.notification_queue_key = "notifications:queue"
        self.priority_queues = {
            NotificationPriority.URGENT: "notifications:queue:urgent",
            NotificationPriority.HIGH: "notifications:queue:high",
            NotificationPriority.NORMAL: "notifications:queue:normal",
            NotificationPriority.LOW: "notifications:queue:low",
        }

        # Cache keys
        self.delivery_status_key_prefix = "notifications:status:"
        self.user_preferences_key_prefix = "notifications:preferences:"
        self.performance_metrics_key = "notifications:metrics:performance"

        # Configuration
        self.max_retries = 3
        self.retry_delays = [60, 300, 900]  # 1min, 5min, 15min
        self.default_timeout = 30.0

    async def send_notification(
        self, notification_data: NotificationData
    ) -> dict[str, JSONValue]:
        """Send a notification with intelligent scheduling and priority handling.

        Args:
            notification_data: Notification data to send

        Returns:
            Dict with send result including notification_id and queue position
        """
        start_time = time.time()

        try:
            # Create notification record
            notification = Notification(
                user_id=notification_data.user_id,
                type=notification_data.type.value,
                title=notification_data.title,
                content=notification_data.content,
                priority=notification_data.priority.value,
                scheduled_at=notification_data.scheduled_at
                or datetime.now(timezone.utc),
                expires_at=notification_data.expires_at,
                notification_metadata=notification_data.notification_metadata,
                template_id=notification_data.template_id,
            )

            # Save to database
            self.session.add(notification)
            await self.session.commit()
            await self.session.refresh(notification)

            # Queue for delivery
            queue_position = await self._queue_notification(notification)

            # Create delivery log entry

            delivery_log = DeliveryLog(
                notification_id=notification.id,
                channel="telegram",  # Default channel
                attempt_number=1,
                status=DeliveryStatus.QUEUED,
                started_at=datetime.now(timezone.utc),
            )
            self.session.add(delivery_log)
            await self.session.commit()

            # Cache delivery status
            await self._cache_delivery_status(
                int(notification.id),
                {
                    "status": DeliveryStatus.QUEUED,
                    "notification_id": notification.id,
                    "queue_position": queue_position,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )

            processing_time = (time.time() - start_time) * 1000

            # Track notification analytics
            if ANALYTICS_AVAILABLE and analytics.enabled:
                analytics.track_custom_event(
                    "notification_sent",
                    {
                        "notification_type": notification_data.type.value,
                        "priority": notification_data.priority.value,
                        "channel": "telegram",
                        "user_id": notification_data.user_id,
                        "processing_time_ms": processing_time,
                    },
                )

            logger.info(
                f"Notification {notification.id} queued successfully in position {queue_position}"
            )

            return {
                "status": "queued",
                "notification_id": notification.id,
                "queue_position": queue_position,
                "priority": notification.priority,
                "processing_time_ms": processing_time,
            }

        except Exception as e:
            logger.error(f"Failed to send notification: {e}")
            await self.session.rollback()
            return {"status": "error", "error": str(e), "notification_id": None}

    async def _queue_notification(self, notification: Notification) -> int:
        """Queue notification in appropriate priority queue.

        Args:
            notification: Notification to queue

        Returns:
            Queue position
        """
        # Get priority queue
        priority_enum = (
            notification.priority
            if isinstance(notification.priority, NotificationPriority)
            else NotificationPriority.NORMAL
        )
        priority_queue_key = self.priority_queues.get(
            priority_enum, self.priority_queues[NotificationPriority.NORMAL]
        )

        # Add to queue
        queue_data = {
            "notification_id": notification.id,
            "user_id": notification.user_id,
            "priority": notification.priority,
            "scheduled_at": notification.scheduled_at.isoformat()
            if notification.scheduled_at
            else None,
        }

        if priority_queue_key:
            await self.redis.lpush(priority_queue_key, json.dumps(queue_data))

            # Get queue position
            queue_position = await self.redis.llen(priority_queue_key)
        else:
            queue_position = 0

        return queue_position

    async def get_delivery_status(self, notification_id: int) -> dict[str, JSONValue]:
        """Get delivery status for a notification.

        Args:
            notification_id: Notification ID to check

        Returns:
            Delivery status information
        """
        # Check cache first
        cached_status = await self.redis.get(
            f"{self.delivery_status_key_prefix}{notification_id}"
        )
        if cached_status:
            return json.loads(cached_status)

        # Query database

        stmt = (
            select(DeliveryLog)
            .where(DeliveryLog.notification_id == notification_id)
            .order_by(desc(DeliveryLog.started_at))
            .limit(1)
        )

        result = await self.session.execute(stmt)
        delivery_log = result.scalar_one_or_none()

        if not delivery_log:
            return {"status": "not_found", "notification_id": notification_id}

        status = {
            "status": delivery_log.status,
            "notification_id": notification_id,
            "channel": delivery_log.channel,
            "attempt_number": delivery_log.attempt_number,
            "success": delivery_log.success,
            "message_id": delivery_log.message_id,
            "error_message": delivery_log.error_message,
            "delivery_time_ms": delivery_log.delivery_time_ms,
            "timestamp": delivery_log.started_at.isoformat(),
        }

        # Cache the status
        await self.redis.setex(
            f"{self.delivery_status_key_prefix}{notification_id}",
            3600,  # 1 hour cache
            json.dumps(status),
        )

        # Track delivery analytics
        if ANALYTICS_AVAILABLE and analytics.enabled:
            analytics.track_custom_event(
                "notification_delivery_status",
                {
                    "notification_id": notification_id,
                    "status": delivery_log.status.value,
                    "channel": delivery_log.channel,
                    "attempt_number": delivery_log.attempt_number,
                    "delivery_time_ms": delivery_log.delivery_time_ms,
                    "has_error": delivery_log.error_message is not None,
                },
            )

        return status

    async def _cache_delivery_status(
        self, notification_id: int, status: dict[str, JSONValue]
    ) -> None:
        """Cache delivery status for fast lookup.

        Args:
            notification_id: Notification ID
            status: Status data to cache
        """
        await self.redis.setex(
            f"{self.delivery_status_key_prefix}{notification_id}",
            3600,  # 1 hour cache
            json.dumps(status),
        )

    async def get_performance_metrics(self) -> dict[str, JSONValue]:
        """Get performance metrics for the notification system.

        Returns:
            Performance metrics including success rates and delivery times
        """
        # Check cache first
        cached_metrics = await self.redis.get(self.performance_metrics_key)
        if cached_metrics:
            return json.loads(cached_metrics)

        # Calculate metrics from database

        # Get recent delivery logs
        stmt = select(DeliveryLog).where(
            DeliveryLog.started_at
            >= datetime.now(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        )
        result = await self.session.execute(stmt)
        delivery_logs = result.scalars().all()

        if not delivery_logs:
            return {
                "total_notifications": 0,
                "delivery_success_rate": 0.0,
                "average_delivery_time_ms": 0,
                "total_failed": 0,
                "total_delivered": 0,
            }

        # Calculate metrics
        total_notifications = len(delivery_logs)
        successful_deliveries = sum(1 for log in delivery_logs if log.success)
        failed_deliveries = total_notifications - successful_deliveries

        success_rate = (
            (successful_deliveries / total_notifications) * 100
            if total_notifications > 0
            else 0
        )

        # Calculate average delivery time
        delivery_times = [
            log.delivery_time_ms
            for log in delivery_logs
            if log.delivery_time_ms is not None
        ]
        avg_delivery_time = (
            sum(delivery_times) / len(delivery_times) if delivery_times else 0
        )

        metrics = {
            "total_notifications": total_notifications,
            "delivery_success_rate": round(success_rate, 2),
            "average_delivery_time_ms": round(avg_delivery_time, 2),
            "total_failed": failed_deliveries,
            "total_delivered": successful_deliveries,
            "calculated_at": datetime.now(timezone.utc).isoformat(),
        }

        # Cache metrics for 5 minutes
        await self.redis.setex(self.performance_metrics_key, 300, json.dumps(metrics))

        return metrics

    async def track_user_interaction(
        self,
        notification_id: int,
        user_id: int,
        interaction_type: str,
        timestamp: Optional[datetime] = None,
    ) -> Union[str, list, bool]:
        """Track user interaction with a notification.

        Args:
            notification_id: Notification ID
            user_id: User ID
            interaction_type: Type of interaction (read, clicked, dismissed, etc.)
            timestamp: Interaction timestamp (defaults to now)

        Returns:
            True if tracking successful
        """
        try:
            if timestamp is None:
                timestamp = datetime.now(timezone.utc)

            # Update notification history

            stmt = select(NotificationHistory).where(
                and_(
                    NotificationHistory.notification_id == notification_id,
                    NotificationHistory.user_id == user_id,
                )
            )
            result = await self.session.execute(stmt)
            history = result.scalar_one_or_none()

            if history:
                if interaction_type == "read" and not history.read_at:
                    history.read_at = timestamp
                elif interaction_type == "clicked" and not history.clicked_at:
                    history.clicked_at = timestamp

                if not history.interaction_data:
                    history.interaction_data = {}
                history.interaction_data[f"{interaction_type}_at"] = (
                    timestamp.isoformat()
                )

                await self.session.commit()

            # Cache interaction data
            interaction_key = f"notifications:interaction:{notification_id}:{user_id}"
            interaction_data = {
                "notification_id": notification_id,
                "user_id": user_id,
                "interaction_type": interaction_type,
                "timestamp": timestamp.isoformat(),
            }

            await self.redis.setex(
                interaction_key, 86400, json.dumps(interaction_data)
            )  # 24 hours

            logger.info(
                f"Tracked {interaction_type} interaction for notification {notification_id} by user {user_id}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to track user interaction: {e}")
            await self.session.rollback()
            return False

    async def get_user_engagement_data(self, user_id: int) -> dict[str, JSONValue]:
        """Get user engagement analytics data.

        Args:
            user_id: User ID to get engagement data for

        Returns:
            User engagement metrics
        """
        try:
            # Get notification history for user

            stmt = (
                select(NotificationHistory)
                .where(NotificationHistory.user_id == user_id)
                .order_by(desc(NotificationHistory.created_at))
                .limit(100)
            )

            result = await self.session.execute(stmt)
            history_records = result.scalars().all()

            if not history_records:
                return {
                    "total_notifications_sent": 0,
                    "total_interactions": 0,
                    "interaction_rate": 0.0,
                    "read_rate": 0.0,
                    "click_rate": 0.0,
                    "user_id": user_id,
                }

            total_sent = len(history_records)
            total_read = sum(1 for record in history_records if record.read_at)
            total_clicked = sum(1 for record in history_records if record.clicked_at)
            total_interactions = total_read + total_clicked

            return {
                "total_notifications_sent": total_sent,
                "total_interactions": total_interactions,
                "total_read": total_read,
                "total_clicked": total_clicked,
                "interaction_rate": round((total_interactions / total_sent) * 100, 2)
                if total_sent > 0
                else 0,
                "read_rate": round((total_read / total_sent) * 100, 2)
                if total_sent > 0
                else 0,
                "click_rate": round((total_clicked / total_sent) * 100, 2)
                if total_sent > 0
                else 0,
                "user_id": user_id,
                "calculated_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get user engagement data: {e}")
            return {"error": str(e), "user_id": user_id}

    async def process_notification_queue(self) -> dict[str, JSONValue]:
        """Process pending notifications from queues.

        Returns:
            Processing results summary
        """
        start_time = time.time()
        processed_count = 0
        failed_count = 0

        try:
            # Process queues in priority order
            for priority in [
                NotificationPriority.URGENT,
                NotificationPriority.HIGH,
                NotificationPriority.NORMAL,
                NotificationPriority.LOW,
            ]:
                queue_key = self.priority_queues[priority]

                # Process up to 10 notifications per priority per batch
                for _ in range(10):
                    queue_data = await self.redis.rpop(queue_key)
                    if not queue_data:
                        break

                    try:
                        notification_data = json.loads(queue_data)
                        notification_id = notification_data["notification_id"]

                        # Get notification from database
                        stmt = select(Notification).where(
                            Notification.id == notification_id
                        )
                        result = await self.session.execute(stmt)
                        notification = result.scalar_one_or_none()

                        if notification:
                            # Process notification (deliver through channels)
                            success = await self._deliver_notification(notification)
                            if success:
                                processed_count += 1
                            else:
                                failed_count += 1
                        else:
                            logger.warning(
                                f"Notification {notification_id} not found in database"
                            )
                            failed_count += 1

                    except Exception as e:
                        logger.error(f"Failed to process queued notification: {e}")
                        failed_count += 1

            processing_time = (time.time() - start_time) * 1000

            results = {
                "processed_count": processed_count,
                "failed_count": failed_count,
                "processing_time_ms": round(processing_time, 2),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

            logger.info(
                f"Processed {processed_count} notifications, {failed_count} failed in {processing_time:.2f}ms"
            )
            return results

        except Exception as e:
            logger.error(f"Failed to process notification queue: {e}")
            return {
                "error": str(e),
                "processed_count": 0,
                "failed_count": 0,
                "processing_time_ms": (time.time() - start_time) * 1000,
            }

    async def _deliver_notification(
        self, notification: Notification
    ) -> Union[str, list, bool]:
        """Deliver notification through appropriate channels.

        Args:
            notification: Notification to deliver

        Returns:
            True if delivery successful
        """
        try:
            # Import here to avoid circular imports
            from src.core.services.channel_delivery_service import (
                ChannelDeliveryService,
            )

            # Get user preferences for channel selection
            user_prefs = await self._get_user_preferences(notification.user_id)
            if not user_prefs:
                # Create default preferences if none exist
                from src.core.services.user_preference_service import (
                    UserPreferenceManager,
                )

                pref_manager = UserPreferenceManager(self.session, self.redis)
                user_prefs = await pref_manager.get_user_preferences(
                    notification.user_id
                )

            # Initialize delivery service
            delivery_service = ChannelDeliveryService(self.session, self.redis)

            # Send through user's enabled channels
            delivery_results = await delivery_service.send_to_all_channels(
                notification, user_prefs
            )

            # Check if any delivery was successful
            success_count = sum(1 for result in delivery_results if result.success)

            # Update notification status
            if success_count > 0:
                # Mark as sent if at least one delivery succeeded
                await self.session.execute(
                    update(Notification)
                    .where(Notification.id == notification.id)
                    .values(sent_at=datetime.now(timezone.utc))
                )

                # Create notification history record
                await self._create_notification_history(notification, delivery_results)

                logger.info(
                    f"Notification {notification.id} delivered successfully via {success_count} channels"
                )
                return True
            else:
                # Mark as failed if all deliveries failed
                logger.error(
                    f"Notification {notification.id} failed to deliver via all channels"
                )
                return False

        except Exception as e:
            logger.error(f"Failed to deliver notification {notification.id}: {e}")
            return False

    async def _create_notification_history(
        self, notification: Notification, delivery_results: list
    ) -> None:
        """Create notification history record.

        Args:
            notification: Notification that was delivered
            delivery_results: List of delivery results
        """
        try:
            # Get successful channels
            successful_channels = [
                result.channel.value for result in delivery_results if result.success
            ]

            # Create history record
            history = NotificationHistory(
                user_id=notification.user_id,
                notification_id=notification.id,
                type=notification.type,
                title=notification.title,
                content_preview=notification.content[:500],  # First 500 chars
                channels_sent=successful_channels,
                first_delivery_at=datetime.now(timezone.utc),
                final_delivery_at=datetime.now(timezone.utc),
                delivery_attempts=len(delivery_results),
            )

            self.session.add(history)
            await self.session.commit()

        except Exception as e:
            logger.error(f"Failed to create notification history: {e}")
            # Don't rollback the main transaction for history creation failure

    async def _get_user_preferences(
        self, user_id: int
    ) -> Optional[UserNotificationPreference]:
        """Get user notification preferences.

        Args:
            user_id: User ID

        Returns:
            User preferences or None if not found
        """
        # Check cache first
        cached_prefs = await self.redis.get(
            f"{self.user_preferences_key_prefix}{user_id}"
        )
        if cached_prefs:
            prefs_data = json.loads(cached_prefs)
            return UserNotificationPreference(**prefs_data)

        # Query database
        stmt = select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == user_id
        )
        result = await self.session.execute(stmt)
        preferences = result.scalar_one_or_none()

        if preferences:
            # Cache preferences
            await self.redis.setex(
                f"{self.user_preferences_key_prefix}{user_id}",
                3600,  # 1 hour cache
                json.dumps(
                    {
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
                ),
            )

        return preferences
