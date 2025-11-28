"""
Smart Scheduling Service
PRP-014: Smart Notification and Alert System

Intelligent notification scheduling based on user activity patterns,
optimal timing analysis, and engagement optimization."""

import contextlib
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Optional, Union, cast

from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.notification import (
    DeliveryLog,
    DeliveryStatus,
    Notification,
    NotificationHistory,
    NotificationPriority,
    NotificationType,
    UserNotificationPreference,
)
from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

logger = logging.getLogger(__name__)


class SmartSchedulingService:
    """Intelligent scheduling service for optimal notification timing."""

    def __init__(self, session: AsyncSession, redis_service: RedisService) -> None:
        """Initialize smart scheduling service.

        Args:
            session: Database session
            redis_service: Redis service for caching and analytics
        """
        self.session = session
        self.redis = redis_service

        # Cache keys
        self.activity_patterns_key_prefix = "user:activity_patterns:"
        self.optimal_times_key_prefix = "user:optimal_times:"
        self.scheduling_stats_key = "scheduling:stats"

        # Default scheduling windows
        self.default_active_windows: dict[str, dict[str, str]] = {
            "weekday": {"start": "09:00", "end": "21:00"},
            "weekend": {"start": "10:00", "end": "22:00"},
        }

        # Priority scheduling rules
        self.priority_scheduling_rules: dict[
            NotificationPriority, dict[str, Union[int, bool]]
        ] = {
            NotificationPriority.URGENT: {
                "max_delay_minutes": 0,
                "skip_quiet_hours": True,
            },
            NotificationPriority.HIGH: {
                "max_delay_minutes": 60,
                "skip_quiet_hours": False,
            },
            NotificationPriority.NORMAL: {
                "max_delay_minutes": 240,
                "skip_quiet_hours": False,
            },
            NotificationPriority.LOW: {
                "max_delay_minutes": 720,
                "skip_quiet_hours": False,
            },
        }

    async def calculate_optimal_send_time(
        self,
        user_id: int,
        notification_type: NotificationType,
        priority: NotificationPriority,
        preferred_time: Optional[datetime] = None,
    ) -> datetime:
        """Calculate optimal send time for a notification.

        Args:
            user_id: Target user ID
            notification_type: Type of notification
            priority: Priority level
            preferred_time: Preferred send time (optional)

        Returns:
            Optimal datetime to send the notification
        """
        now = datetime.utcnow()

        # Get user preferences
        preferences = await self._get_user_preferences(user_id)

        # Get user activity patterns
        activity_patterns = await self._get_user_activity_patterns(user_id)

        # Start with preferred time or now
        candidate_time = preferred_time if preferred_time else now

        # For urgent notifications, send immediately unless blocked
        if priority == NotificationPriority.URGENT:
            if not await self._is_in_quiet_hours(candidate_time, preferences):
                return candidate_time
            # Urgent notifications can skip quiet hours based on rules
            if self.priority_scheduling_rules[priority]["skip_quiet_hours"]:
                return candidate_time

        # Find next optimal time within constraints
        max_delay = timedelta(
            minutes=self.priority_scheduling_rules[priority]["max_delay_minutes"]
        )
        latest_send_time = now + max_delay

        optimal_time = await self._find_optimal_time_in_window(
            candidate_time, latest_send_time, preferences, activity_patterns, priority
        )

        # Cache the decision for analytics
        await self._cache_scheduling_decision(user_id, notification_type, optimal_time)

        return optimal_time

    async def get_user_activity_patterns(self, user_id: int) -> dict[str, JSONValue]:
        """Get analyzed activity patterns for a user.

        Args:
            user_id: User ID to analyze

        Returns:
            Dictionary containing activity pattern analysis
        """
        return await self._get_user_activity_patterns(user_id)

    async def update_activity_patterns(
        self, user_id: int, interaction_data: dict[str, JSONValue]
    ) -> None:
        """Update user activity patterns based on new interaction data.

        Args:
            user_id: User ID to update
            interaction_data: Dictionary with interaction details (timestamp, type)
        """
        timestamp_value = interaction_data.get("timestamp", datetime.utcnow())
        timestamp = (
            timestamp_value
            if isinstance(timestamp_value, datetime)
            else datetime.utcnow()
        )

        # Get existing patterns
        patterns = await self._get_user_activity_patterns(user_id)

        # Update hour-based activity
        hour = timestamp.hour
        day_of_week = timestamp.weekday()  # 0 = Monday, 6 = Sunday

        # Safely get and update hourly activity
        hourly_activity = patterns.get("hourly_activity", {})
        if isinstance(hourly_activity, dict):
            hourly_dict = cast("dict[str, JSONValue]", hourly_activity)
        else:
            hourly_dict = {str(h): 0 for h in range(24)}

        # Safely get and update daily activity
        daily_activity = patterns.get("daily_activity", {})
        if isinstance(daily_activity, dict):
            daily_dict = cast("dict[str, JSONValue]", daily_activity)
        else:
            daily_dict = {str(d): 0 for d in range(7)}

        # Update counters
        hourly_str_key = str(hour)
        daily_str_key = str(day_of_week)

        current_hourly = hourly_dict.get(hourly_str_key, 0)
        current_daily = daily_dict.get(daily_str_key, 0)

        hourly_dict[hourly_str_key] = (
            current_hourly if isinstance(current_hourly, int) else 0
        ) + 1
        daily_dict[daily_str_key] = (
            current_daily if isinstance(current_daily, int) else 0
        ) + 1

        # Update patterns with corrected dictionaries
        patterns["hourly_activity"] = hourly_dict
        patterns["daily_activity"] = daily_dict

        # Calculate engagement scores
        patterns["engagement_scores"] = await self._calculate_engagement_scores(user_id)

        # Update peak activity windows
        patterns["peak_windows"] = self._identify_peak_windows(patterns)

        # Cache updated patterns
        cache_key = f"{self.activity_patterns_key_prefix}{user_id}"
        await self.redis.setex(cache_key, 86400, json.dumps(patterns))  # 24 hours TTL

        logger.info(f"Updated activity patterns for user {user_id}")

    async def should_batch_notifications(
        self, user_id: int, notification_type: NotificationType
    ) -> bool:
        """Determine if notifications should be batched for this user.

        Args:
            user_id: User ID to check
            notification_type: Type of notification

        Returns:
            True if notifications should be batched
        """
        patterns = await self._get_user_activity_patterns(user_id)

        # Check if user has frequent activity (good candidate for batching)
        engagement_scores = patterns.get("engagement_scores", {})
        if engagement_scores:
            engagement_scores_dict = cast("dict[str, JSONValue]", engagement_scores)
            avg_daily_interactions = engagement_scores_dict.get(
                "avg_daily_interactions", 0
            )
            if (
                isinstance(avg_daily_interactions, (int, float))
                and avg_daily_interactions > 20
            ):  # Highly active users
                return True

        # Check if this notification type is suitable for batching
        batchable_types = {
            NotificationType.INFO,
            NotificationType.SUCCESS,
            NotificationType.ACHIEVEMENT,
        }

        return notification_type in batchable_types

    async def get_batch_scheduling_window(self, user_id: int) -> dict[str, JSONValue]:
        """Get optimal window for batched notifications.

        Args:
            user_id: User ID

        Returns:
            Dictionary with batch window information
        """
        patterns = await self._get_user_activity_patterns(user_id)

        # Find peak activity window
        peak_windows = patterns.get("peak_windows", {})
        if isinstance(peak_windows, dict):
            overall_peak = peak_windows.get("overall_peak", {})
            if isinstance(overall_peak, dict):
                start_hour = overall_peak.get("start_hour", 10)
                end_hour = overall_peak.get("end_hour", 14)
                confidence = overall_peak.get("confidence", 0.5)
                return {
                    "start_hour": start_hour if isinstance(start_hour, int) else 10,
                    "end_hour": end_hour if isinstance(end_hour, int) else 14,
                    "confidence": confidence
                    if isinstance(confidence, (int, float))
                    else 0.5,
                }

        # Fallback to default windows
        return {
            "start_hour": 10,
            "end_hour": 14,
            "confidence": 0.5,
        }

    async def get_scheduling_analytics(
        self, user_id: Optional[int] = None
    ) -> dict[str, JSONValue]:
        """Get scheduling analytics and performance metrics.

        Args:
            user_id: Specific user ID or None for global analytics

        Returns:
            Analytics dictionary
        """
        if user_id:
            return await self._get_user_scheduling_analytics(user_id)
        else:
            return await self._get_global_scheduling_analytics()

    # Private helper methods

    async def _get_user_preferences(self, user_id: int) -> dict[str, JSONValue]:
        """Get user notification preferences."""
        result = await self.session.execute(
            select(UserNotificationPreference).where(
                UserNotificationPreference.user_id == user_id
            )
        )
        preference = result.scalar_one_or_none()

        if not preference:
            return {"quiet_hours_enabled": False}

        return {
            "quiet_hours_enabled": preference.quiet_hours_enabled,
            "quiet_hours_start": preference.quiet_hours_start,
            "quiet_hours_end": preference.quiet_hours_end,
            "timezone": preference.timezone,
        }

    async def _get_user_activity_patterns(self, user_id: int) -> dict[str, JSONValue]:
        """Get cached or calculate user activity patterns."""
        cache_key = f"{self.activity_patterns_key_prefix}{user_id}"

        # Try cache first
        cached_patterns = await self.redis.get(cache_key)
        if cached_patterns:
            with contextlib.suppress(json.JSONDecodeError, TypeError):
                patterns_data = json.loads(cached_patterns)
                # Ensure the cached data conforms to expected type
                if isinstance(patterns_data, dict):
                    # Convert all values to proper JSONValue types
                    return cast("dict[str, JSONValue]", patterns_data)

        # Calculate from database
        patterns = await self._calculate_activity_patterns(user_id)

        # Cache for future use
        await self.redis.setex(cache_key, 86400, json.dumps(patterns))

        return patterns

    async def _calculate_activity_patterns(self, user_id: int) -> dict[str, JSONValue]:
        """Calculate activity patterns from user interaction history."""
        # Get recent notification interactions
        cutoff_date = datetime.utcnow() - timedelta(days=30)

        result = await self.session.execute(
            select(NotificationHistory)
            .where(
                and_(
                    NotificationHistory.user_id == user_id,
                    NotificationHistory.read_at >= cutoff_date,
                )
            )
            .order_by(desc(NotificationHistory.read_at))
        )
        interactions = result.scalars().all()

        if not interactions:
            return cast(
                "dict[str, JSONValue]",
                {
                    "hourly_activity": {str(h): 0 for h in range(24)},
                    "daily_activity": {str(d): 0 for d in range(7)},
                    "engagement_scores": {"avg_daily_interactions": 0},
                    "peak_windows": {
                        "overall_peak": {
                            "start_hour": 10,
                            "end_hour": 14,
                            "confidence": 0.5,
                        }
                    },
                },
            )

        # Analyze interaction patterns
        hourly_activity: dict[str, int] = {str(h): 0 for h in range(24)}
        daily_activity: dict[str, int] = {str(d): 0 for d in range(7)}

        for interaction in interactions:
            if interaction.read_at:
                hour = interaction.read_at.hour
                day_of_week = interaction.read_at.weekday()

                hourly_activity[str(hour)] += 1
                daily_activity[str(day_of_week)] += 1

        # Calculate engagement scores
        total_interactions = len(interactions)
        avg_daily_interactions = total_interactions / 30  # 30-day window

        # Identify peak windows
        peak_windows = self._identify_peak_windows(
            {
                "hourly_activity": hourly_activity,
                "daily_activity": daily_activity,
            }
        )

        return cast(
            "dict[str, JSONValue]",
            {
                "hourly_activity": hourly_activity,
                "daily_activity": daily_activity,
                "engagement_scores": {
                    "avg_daily_interactions": avg_daily_interactions,
                    "total_interactions": total_interactions,
                },
                "peak_windows": peak_windows,
            },
        )

    def _identify_peak_windows(
        self, patterns: dict[str, JSONValue]
    ) -> dict[str, JSONValue]:
        """Identify peak activity windows from patterns."""
        hourly = patterns.get("hourly_activity", {})
        hourly_dict = cast("dict[str, JSONValue]", hourly) if hourly else {}

        # Find peak hours
        if hourly_dict:
            hourly_values = list(hourly_dict.values())
            # Filter to numeric values and find max
            numeric_values = [v for v in hourly_values if isinstance(v, (int, float))]
            if numeric_values:
                max_hourly = max(numeric_values)
                peak_hours = [
                    h
                    for h, count in hourly_dict.items()
                    if isinstance(count, (int, float)) and count == max_hourly
                ]
                peak_hour = int(peak_hours[0]) if peak_hours else 14
            else:
                peak_hour = 14
        else:
            peak_hour = 14

        # Create 3-hour window around peak
        window_start = max(0, peak_hour - 1)
        window_end = min(23, peak_hour + 1)

        # Calculate confidence based on activity distribution
        confidence = 0.5  # Default confidence
        if hourly_dict:
            hourly_numeric = {
                k: v for k, v in hourly_dict.items() if isinstance(v, (int, float))
            }
            if hourly_numeric and max(hourly_numeric.values()) > 0:
                total_activity = sum(hourly_numeric.values())
                peak_activity = sum(
                    hourly_numeric.get(str(h), 0)
                    for h in range(window_start, window_end + 1)
                    if isinstance(hourly_numeric.get(str(h), 0), (int, float))
                )
                confidence = min(
                    0.9, peak_activity / total_activity if total_activity > 0 else 0
                )

        return cast(
            "dict[str, JSONValue]",
            {
                "overall_peak": {
                    "start_hour": window_start,
                    "end_hour": window_end,
                    "confidence": confidence,
                }
            },
        )

    async def _calculate_engagement_scores(self, user_id: int) -> dict[str, JSONValue]:
        """Calculate engagement scores for the user."""
        # Get notification delivery and interaction stats
        cutoff_date = datetime.utcnow() - timedelta(days=30)

        # Get delivered notifications via DeliveryLog
        delivered_result = await self.session.execute(
            select(func.count(DeliveryLog.id))
            .join(Notification, DeliveryLog.notification_id == Notification.id)
            .where(
                and_(
                    Notification.user_id == user_id,
                    DeliveryLog.started_at >= cutoff_date,
                    DeliveryLog.status == DeliveryStatus.DELIVERED,
                )
            )
        )
        delivered_count = delivered_result.scalar() or 0

        # Get interacted notifications (read notifications)
        interacted_result = await self.session.execute(
            select(func.count(NotificationHistory.id)).where(
                and_(
                    NotificationHistory.user_id == user_id,
                    NotificationHistory.read_at >= cutoff_date,
                )
            )
        )
        interacted_count = interacted_result.scalar() or 0

        # Calculate engagement rate
        engagement_rate = (
            (interacted_count / delivered_count) if delivered_count > 0 else 0
        )

        # Calculate average daily interactions
        avg_daily_interactions = interacted_count / 30

        return cast(
            "dict[str, JSONValue]",
            {
                "engagement_rate": engagement_rate,
                "avg_daily_interactions": avg_daily_interactions,
                "delivered_count": delivered_count,
                "interacted_count": interacted_count,
            },
        )

    async def _is_in_quiet_hours(
        self, timestamp: datetime, preferences: dict[str, JSONValue]
    ) -> bool:
        """Check if timestamp falls within user's quiet hours."""
        quiet_hours_enabled = preferences.get("quiet_hours_enabled", False)
        if not isinstance(quiet_hours_enabled, bool) or not quiet_hours_enabled:
            return False

        quiet_start = preferences.get("quiet_hours_start", "22:00")
        quiet_end = preferences.get("quiet_hours_end", "08:00")

        # Ensure the values are strings
        if not isinstance(quiet_start, str) or not isinstance(quiet_end, str):
            return False

        try:
            start_time = datetime.strptime(quiet_start, "%H:%M").time()
            end_time = datetime.strptime(quiet_end, "%H:%M").time()
            current_time = timestamp.time()

            if start_time <= end_time:
                # Same day (e.g., 22:00 to 08:00 crosses midnight)
                return bool(start_time <= current_time or current_time <= end_time)
            else:
                # Normal range (e.g., 01:00 to 06:00)
                return bool(start_time <= current_time <= end_time)
        except ValueError:
            logger.warning(f"Invalid quiet hours format: {quiet_start} - {quiet_end}")
            return False

    async def _find_optimal_time_in_window(
        self,
        start_time: datetime,
        end_time: datetime,
        preferences: dict[str, JSONValue],
        activity_patterns: dict[str, JSONValue],
        _priority: NotificationPriority,
    ) -> datetime:
        """Find optimal send time within given window."""
        current_time = start_time

        # Try to find optimal time in 15-minute increments
        while current_time <= end_time:
            # Check if not in quiet hours (unless priority allows)
            if not await self._is_in_quiet_hours(
                current_time, preferences
            ) and self._is_good_activity_time(current_time, activity_patterns):
                return current_time

            # Move to next 15-minute interval
            current_time += timedelta(minutes=15)

        # If no optimal time found, return the earliest allowed time
        return start_time

    def _is_good_activity_time(
        self, timestamp: datetime, activity_patterns: dict[str, JSONValue]
    ) -> bool:
        """Check if timestamp aligns with user's activity patterns."""
        hour = timestamp.hour
        day_of_week = timestamp.weekday()

        hourly_activity = activity_patterns.get("hourly_activity", {})
        daily_activity = activity_patterns.get("daily_activity", {})

        # Cast to proper types
        hourly_dict = (
            cast("dict[str, JSONValue]", hourly_activity) if hourly_activity else {}
        )
        daily_dict = (
            cast("dict[str, JSONValue]", daily_activity) if daily_activity else {}
        )

        # Check if this hour has reasonable activity
        if hourly_dict:
            hour_activity = hourly_dict.get(str(hour), 0)
            # Filter to numeric values for sum
            hourly_numeric = {
                k: v for k, v in hourly_dict.items() if isinstance(v, (int, float))
            }
            total_hourly = sum(hourly_numeric.values())
            if total_hourly > 0 and isinstance(hour_activity, (int, float)):
                hour_ratio = hour_activity / total_hourly
                # Require at least 3% of total activity for this hour
                if hour_ratio < 0.03:
                    return False

        # Check if this day has reasonable activity
        if daily_dict:
            day_activity = daily_dict.get(str(day_of_week), 0)
            # Filter to numeric values for sum
            daily_numeric = {
                k: v for k, v in daily_dict.items() if isinstance(v, (int, float))
            }
            total_daily = sum(daily_numeric.values())
            if total_daily > 0 and isinstance(day_activity, (int, float)):
                day_ratio = day_activity / total_daily
                # Require at least 10% of total activity for this day
                if day_ratio < 0.10:
                    return False

        return True

    async def _cache_scheduling_decision(
        self,
        user_id: int,
        notification_type: NotificationType,
        scheduled_time: datetime,
    ) -> None:
        """Cache scheduling decision for analytics."""
        key = f"{self.scheduling_stats_key}:decisions"

        decision_data = {
            "user_id": user_id,
            "notification_type": notification_type.value,
            "scheduled_at": scheduled_time.isoformat(),
            "calculated_at": datetime.utcnow().isoformat(),
        }

        # Add to a list (using Redis list)
        await self.redis.lpush(key, json.dumps(decision_data))
        await self.redis.expire(key, 604800)  # 7 days TTL

        # Trim list to last 1000 decisions
        await self.redis.ltrim(key, 0, 999)

    async def _get_user_scheduling_analytics(
        self, user_id: int
    ) -> dict[str, JSONValue]:
        """Get scheduling analytics for specific user."""
        patterns = await self._get_user_activity_patterns(user_id)

        return {
            "user_id": user_id,
            "activity_patterns": patterns,
            "optimal_send_windows": patterns.get("peak_windows", {}),
            "engagement_metrics": patterns.get("engagement_scores", {}),
        }

    async def _get_global_scheduling_analytics(self) -> dict[str, JSONValue]:
        """Get global scheduling analytics."""
        # Get global stats from Redis
        stats_key = f"{self.scheduling_stats_key}:decisions"

        recent_decisions = []
        decisions_data = await self.redis.lrange(stats_key, 0, 99)  # Last 100 decisions

        def safe_load_json(data: str) -> Optional[dict[str, Any]]:
            """Safely load JSON string."""
            try:
                return json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return None

        valid_decisions = [
            safe_load_json(decision_json) for decision_json in decisions_data
        ]
        recent_decisions.extend([d for d in valid_decisions if d is not None])

        # Analyze patterns
        notification_types: dict[str, int] = {}
        scheduling_delays = []

        now = datetime.utcnow()

        for decision in recent_decisions:
            # Count notification types
            ntype = decision.get("notification_type", "unknown")
            if isinstance(ntype, str):
                notification_types[ntype] = notification_types.get(ntype, 0) + 1

            # Calculate scheduling delays
            calculated_at_str = decision.get("calculated_at")
            scheduled_at_str = decision.get("scheduled_at")
            if isinstance(calculated_at_str, str) and isinstance(scheduled_at_str, str):
                try:
                    calculated_at = datetime.fromisoformat(calculated_at_str)
                    scheduled_at = datetime.fromisoformat(scheduled_at_str)
                    delay = (
                        scheduled_at - calculated_at
                    ).total_seconds() / 3600  # hours
                    scheduling_delays.append(delay)
                except ValueError:
                    # Skip invalid datetime strings
                    continue

        avg_delay = (
            sum(scheduling_delays) / len(scheduling_delays) if scheduling_delays else 0
        )

        return cast(
            "dict[str, JSONValue]",
            {
                "total_decisions_analyzed": len(recent_decisions),
                "notification_type_distribution": notification_types,
                "average_scheduling_delay_hours": avg_delay,
                "analysis_period_hours": 24,  # We analyze recent decisions
                "generated_at": now.isoformat(),
            },
        )


class FrequencyController:
    """Controls notification frequency to prevent user fatigue."""

    def __init__(self, redis_service: RedisService) -> None:
        self.redis_service = redis_service
        self.frequency_key_prefix = "notification_frequency:"
        self.hourly_limit_key = ":hourly_limit"
        self.daily_limit_key = ":daily_limit"

    async def check_frequency_limit(
        self, user_id: int, _notification_type: str, period: str = "hourly"
    ) -> bool:
        """Check if user has reached notification frequency limit.

        Args:
            user_id: User ID
            notification_type: Type of notification
            period: 'hourly' or 'daily'

        Returns:
            True if user can receive more notifications, False if limit reached
        """
        limit_suffix = (
            self.hourly_limit_key if period == "hourly" else self.daily_limit_key
        )
        cache_key = f"{self.frequency_key_prefix}{user_id}{limit_suffix}"

        current_count = await self.redis_service.get(cache_key)
        if current_count is None:
            return True

        limit = 10 if period == "hourly" else 50
        return int(current_count) < limit

    async def increment_frequency_count(
        self, user_id: int, _notification_type: str, period: str = "hourly"
    ) -> None:
        """Increment notification frequency counter.

        Args:
            user_id: User ID
            notification_type: Type of notification
            period: 'hourly' or 'daily'
        """
        limit_suffix = (
            self.hourly_limit_key if period == "hourly" else self.daily_limit_key
        )
        cache_key = f"{self.frequency_key_prefix}{user_id}{limit_suffix}"

        current_count = await self.redis_service.get(cache_key)
        new_count = int(current_count) if current_count else 0
        new_count += 1

        if period == "hourly":
            await self.redis_service.setex(
                cache_key, 3600, str(new_count)
            )  # 1 hour TTL
        else:
            await self.redis_service.setex(
                cache_key, 86400, str(new_count)
            )  # 24 hours TTL
