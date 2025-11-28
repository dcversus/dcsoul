"""
Notification API Handlers
PRP-014: Smart Notification and Alert System

REST API endpoints for notification system management and analytics.
"""

import logging
from datetime import datetime, timezone

from aiohttp import web

from src.core.models.notification import (
    NotificationChannel,
    NotificationData,
    NotificationPriority,
    NotificationType,
)
from src.core.services.database import AsyncSessionLocal
from src.core.services.notification_analytics import NotificationAnalyticsService
from src.core.services.notification_engine import NotificationEngine
from src.core.services.user_preference_service import UserPreferenceManager
from src.infrastructure.cache.redis_service import get_redis_client

logger = logging.getLogger(__name__)


async def send_notification_handler(request: web.Request) -> web.Response:
    """Handle POST /api/notifications/send - Send a notification."""
    try:
        data = await request.json()

        # Validate required fields
        required_fields = ["user_id", "title", "content"]
        for field in required_fields:
            if field not in data:
                return web.json_response(
                    {"error": f"Missing required field: {field}"}, status=400
                )

        # Create notification data
        notification_data = NotificationData(
            user_id=int(data["user_id"]),
            type=NotificationType(data.get("type", "info")),
            title=data["title"],
            content=data["content"],
            priority=NotificationPriority(data.get("priority", "normal")),
            scheduled_at=datetime.fromisoformat(data["scheduled_at"]).replace(
                tzinfo=timezone.utc
            )
            if data.get("scheduled_at")
            else None,
            expires_at=datetime.fromisoformat(data["expires_at"]).replace(
                tzinfo=timezone.utc
            )
            if data.get("expires_at")
            else None,
            notification_metadata=data.get("metadata"),
        )

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            notification_engine = NotificationEngine(session, redis_service)

            result = await notification_engine.send_notification(notification_data)

            return web.json_response(
                {
                    "success": True,
                    "notification_id": result.get("notification_id"),
                    "status": result.get("status"),
                    "queue_position": result.get("queue_position"),
                    "processing_time_ms": result.get("processing_time_ms"),
                }
            )

    except Exception as e:
        logger.error(f"Error sending notification: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_notification_status_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/{id}/status - Get notification status."""
    try:
        notification_id = int(request.match_info["id"])

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            notification_engine = NotificationEngine(session, redis_service)

            status = await notification_engine.get_delivery_status(notification_id)

            return web.json_response(status)

    except ValueError:
        return web.json_response({"error": "Invalid notification ID"}, status=400)
    except Exception as e:
        logger.error(f"Error getting notification status: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_user_notifications_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/user/{user_id} - Get user's notifications."""
    try:
        user_id = int(request.match_info["user_id"])
        limit = int(request.query.get("limit", "50"))
        offset = int(request.query.get("offset", "0"))

        async with AsyncSessionLocal() as session:
            from sqlalchemy import desc, select

            from src.core.models.notification import NotificationHistory

            stmt = (
                select(NotificationHistory)
                .where(NotificationHistory.user_id == user_id)
                .order_by(desc(NotificationHistory.first_delivery_at))
                .limit(limit)
                .offset(offset)
            )

            result = await session.execute(stmt)
            notifications = result.scalars().all()

            # Convert to JSON-serializable format
            notification_list = [
                {
                    "id": notif.id,
                    "notification_id": notif.notification_id,
                    "type": notif.type,
                    "title": notif.title,
                    "content_preview": notif.content_preview,
                    "channels_sent": notif.channels_sent,
                    "first_delivery_at": notif.first_delivery_at.isoformat()
                    if notif.first_delivery_at
                    else None,
                    "read_at": notif.read_at.isoformat() if notif.read_at else None,
                    "clicked_at": notif.clicked_at.isoformat()
                    if notif.clicked_at
                    else None,
                    "delivery_attempts": notif.delivery_attempts,
                }
                for notif in notifications
            ]

            return web.json_response(
                {
                    "user_id": user_id,
                    "notifications": notification_list,
                    "total": len(notification_list),
                    "limit": limit,
                    "offset": offset,
                }
            )

    except ValueError:
        return web.json_response({"error": "Invalid user ID or parameters"}, status=400)
    except Exception as e:
        logger.error(f"Error getting user notifications: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_system_analytics_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/analytics - Get system notification analytics."""
    try:
        period_days = int(request.query.get("period", "7"))

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            analytics_service = NotificationAnalyticsService(session, redis_service)

            analytics = await analytics_service.get_system_metrics(period_days)

            return web.json_response(analytics)

    except ValueError:
        return web.json_response({"error": "Invalid period parameter"}, status=400)
    except Exception as e:
        logger.error(f"Error getting system analytics: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_user_analytics_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/analytics/user/{user_id} - Get user analytics."""
    try:
        user_id = int(request.match_info["user_id"])
        period_days = int(request.query.get("period", "30"))

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            analytics_service = NotificationAnalyticsService(session, redis_service)

            analytics = await analytics_service.get_user_analytics(user_id, period_days)

            return web.json_response(analytics)

    except ValueError:
        return web.json_response(
            {"error": "Invalid user ID or period parameter"}, status=400
        )
    except Exception as e:
        logger.error(f"Error getting user analytics: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_user_preferences_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/preferences/user/{user_id} - Get user preferences."""
    try:
        user_id = int(request.match_info["user_id"])

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            preference_manager = UserPreferenceManager(session, redis_service)

            preferences = await preference_manager.get_user_preferences(user_id)

            return web.json_response(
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
            )

    except ValueError:
        return web.json_response({"error": "Invalid user ID"}, status=400)
    except Exception as e:
        logger.error(f"Error getting user preferences: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def update_user_preferences_handler(request: web.Request) -> web.Response:
    """Handle PUT /api/notifications/preferences/user/{user_id} - Update user preferences."""
    try:
        user_id = int(request.match_info["user_id"])
        data = await request.json()

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            preference_manager = UserPreferenceManager(session, redis_service)

            # Update preferences with provided data
            preferences = await preference_manager.update_preferences(
                user_id=user_id,
                enabled_channels=[
                    NotificationChannel(channel)
                    for channel in data.get("enabled_channels", [])
                ]
                if data.get("enabled_channels")
                else None,
                preferred_channel=NotificationChannel(data["preferred_channel"])
                if "preferred_channel" in data
                else None,
                quiet_hours_enabled=data.get("quiet_hours_enabled"),
                quiet_hours_start=data.get("quiet_hours_start"),
                quiet_hours_end=data.get("quiet_hours_end"),
                timezone=data.get("timezone"),
                max_notifications_per_hour=data.get("max_notifications_per_hour"),
                max_notifications_per_day=data.get("max_notifications_per_day"),
                enabled_types=[
                    NotificationType(ntype) for ntype in data.get("enabled_types", [])
                ]
                if data.get("enabled_types")
                else None,
                language=data.get("language"),
                email_address=data.get("email_address"),
                email_enabled=data.get("email_enabled"),
            )

            return web.json_response(
                {
                    "success": True,
                    "user_id": preferences.user_id,
                    "updated_at": preferences.updated_at.isoformat()
                    if preferences.updated_at
                    else None,
                }
            )

    except ValueError as e:
        return web.json_response({"error": f"Invalid data: {e!s}"}, status=400)
    except Exception as e:
        logger.error(f"Error updating user preferences: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def track_notification_event_handler(request: web.Request) -> web.Response:
    """Handle POST /api/notifications/events - Track notification events."""
    try:
        data = await request.json()

        # Validate required fields
        required_fields = ["notification_id", "event_type", "user_id"]
        for field in required_fields:
            if field not in data:
                return web.json_response(
                    {"error": f"Missing required field: {field}"}, status=400
                )

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            analytics_service = NotificationAnalyticsService(session, redis_service)

            result = await analytics_service.track_notification_event(
                notification_id=int(data["notification_id"]),
                event_type=data["event_type"],
                user_id=int(data["user_id"]),
                metadata=data.get("metadata"),
            )

            return web.json_response(
                {
                    "success": result,
                    "event_tracked": True,
                }
            )

    except ValueError:
        return web.json_response({"error": "Invalid data format"}, status=400)
    except Exception as e:
        logger.error(f"Error tracking notification event: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_performance_report_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/reports/performance - Get performance report."""
    try:
        period_days = int(request.query.get("period", "7"))

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            analytics_service = NotificationAnalyticsService(session, redis_service)

            report = await analytics_service.get_performance_report(period_days)

            return web.json_response(report)

    except ValueError:
        return web.json_response({"error": "Invalid period parameter"}, status=400)
    except Exception as e:
        logger.error(f"Error getting performance report: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def get_engagement_report_handler(request: web.Request) -> web.Response:
    """Handle GET /api/notifications/reports/engagement - Get engagement report."""
    try:
        period_days = int(request.query.get("period", "30"))

        async with AsyncSessionLocal() as session:
            redis_service = get_redis_client()
            analytics_service = NotificationAnalyticsService(session, redis_service)

            report = await analytics_service.get_engagement_report(period_days)

            return web.json_response(report)

    except ValueError:
        return web.json_response({"error": "Invalid period parameter"}, status=400)
    except Exception as e:
        logger.error(f"Error getting engagement report: {e}")
        return web.json_response({"error": str(e)}, status=500)
