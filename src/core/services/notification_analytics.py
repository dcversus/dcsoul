"""
Notification Analytics Service
PRP-014: Smart Notification and Alert System

Analytics and reporting for notification performance, user engagement,
and delivery optimization with strict type safety."""

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Union, cast

from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.notification import (
    DeliveryLog,
    DeliveryStatus,
    Notification,
    NotificationHistory,
)
from src.infrastructure.cache.redis_service import RedisService

# Type aliases for complex return types
ContentStatsDict = dict[str, dict[str, Union[int, float]]]


# Type definitions for notification analytics
@dataclass
class ChannelPerformanceStats:
    total: int
    successful: int
    failed: int
    success_rate: float
    average_delivery_time_ms: float
    delivery_times: list[float]


@dataclass
class ChannelReliabilityStats:
    total: int
    successful: int
    reliability_score: float
    avg_time: float


@dataclass
class ContentEngagementStats:
    total: int
    read: int
    clicked: int
    read_rate: float
    click_rate: float


@dataclass
class NotificationEventMetadata:
    notification_id: int
    event_type: str
    timestamp: datetime
    user_id: int
    channel: str
    metadata: dict[str, Union[int, str, float]]


@dataclass
class NotificationPerformance:
    average_delivery_time_ms: float
    delivery_success_rate: float
    performance_score: float
    total_delivery_attempts: int


@dataclass
class DeliveryPerformance:
    total_deliveries: int
    average_delivery_time_ms: float
    performance_distribution: dict[str, int]
    deliveries_with_timing: int
    no_data: bool = False


@dataclass
class DeliveryErrorAnalysis:
    total_failures: int
    failure_rate: float
    error_types: dict[str, int]
    errors_by_channel: dict[str, int]
    no_failures: bool = False


@dataclass
class PerformanceTrends:
    trend_analysis: str
    message: str


@dataclass
class ActivityPatterns:
    most_active_hours: list[tuple[int, int]]
    most_active_days: list[tuple[str, int]]
    hourly_distribution: dict[int, int]
    daily_distribution: dict[str, int]


@dataclass
class UserSegmentation:
    highly_engaged: int
    moderately_engaged: int
    lowly_engaged: int
    disengaged: int


@dataclass
class UserAnalyticsData:
    user_id: int
    period_days: int
    engagement: dict[str, Union[int, float]]
    preferences: dict[str, Union[dict[str, Union[int, float, str]], dict[str, int]]]
    activity_patterns: ActivityPatterns
    generated_at: str
    no_data: bool = False


@dataclass
class SystemNotificationMetrics:
    period_days: int
    total_notifications: int
    delivered_notifications: int
    failed_notifications: int
    delivery_success_rate: float
    engagement: dict[str, Union[int, float]]
    performance: NotificationPerformance
    breakdowns: dict[str, Union[dict[str, int], dict[str, ChannelPerformanceStats]]]
    generated_at: str


@dataclass
class PerformanceReportData:
    period_days: int
    delivery_performance: DeliveryPerformance
    error_analysis: DeliveryErrorAnalysis
    performance_trends: PerformanceTrends
    channel_reliability: dict[str, ChannelReliabilityStats]
    generated_at: str


@dataclass
class EngagementReportData:
    period_days: int
    overall_engagement: dict[str, Union[int, float]]
    time_patterns: dict[str, dict[str, float]]
    content_engagement: ContentStatsDict
    user_segments: UserSegmentation
    generated_at: str


logger = logging.getLogger(__name__)

# Type aliases for complex return types (defined before classes)
NotificationTypeBreakdown = dict[str, int]
PriorityBreakdown = dict[str, int]
ChannelPerformanceDict = dict[str, ChannelPerformanceStats]
TypePreferenceDict = dict[str, dict[str, Union[int, float, str]]]
ChannelEffectivenessDict = dict[str, dict[str, Union[int, float, str]]]
ActivityDict = dict[
    str, Union[int, float, str, list[str], dict[str, Union[int, float, str]]]
]
HourlyEngagementDict = dict[str, float]
DailyEngagementDict = dict[str, float]


class NotificationAnalyticsService:
    """Analytics service for notification performance and user engagement."""

    def __init__(self, session: AsyncSession, redis_service: RedisService) -> None:
        """Initialize notification analytics service.

        Args:
            session: Database session
            redis_service: Redis service for caching analytics data
        """
        self.session = session
        self.redis = redis_service

        # Cache keys
        self.metrics_cache_key = "analytics:metrics"
        self.user_metrics_key_prefix = "analytics:user:"
        self.performance_report_key_prefix = "analytics:performance:"
        self.engagement_report_key_prefix = "analytics:engagement:"

        # Analytics data retention
        self.default_period_days = 30
        self.cache_ttl = 300  # 5 minutes

    async def get_system_metrics(
        self, period_days: int = 7
    ) -> Union[SystemNotificationMetrics, dict[str, Union[str, int]]]:
        """Get comprehensive system notification metrics.

        Args:
            period_days: Number of days to analyze

        Returns:
            System metrics dictionary
        """
        try:
            # Check cache first
            cache_key = f"{self.metrics_cache_key}:{period_days}"
            cached_metrics = await self.redis.get_json(cache_key)
            if cached_metrics:
                return cast(
                    "Union[SystemNotificationMetrics, dict[str, Union[str, int]]]",
                    cached_metrics,
                )

            cutoff_date = datetime.utcnow() - timedelta(days=period_days)

            # Get overall notification metrics
            total_notifications = await self._count_total_notifications(cutoff_date)
            delivered_notifications = await self._count_delivered_notifications(
                cutoff_date
            )
            failed_notifications = await self._count_failed_notifications(cutoff_date)

            # Calculate delivery rates
            delivery_success_rate = (
                (delivered_notifications / total_notifications) * 100
                if total_notifications > 0
                else 0
            )

            # Get engagement metrics
            engagement_metrics = await self._calculate_engagement_metrics(cutoff_date)

            # Get performance metrics
            performance_metrics = await self._calculate_performance_metrics(cutoff_date)

            # Get type and priority breakdowns
            type_breakdown = await self._get_notification_type_breakdown(cutoff_date)
            priority_breakdown = await self._get_priority_breakdown(cutoff_date)
            channel_breakdown = await self._get_channel_performance(cutoff_date)

            metrics = SystemNotificationMetrics(
                period_days=period_days,
                total_notifications=total_notifications,
                delivered_notifications=delivered_notifications,
                failed_notifications=failed_notifications,
                delivery_success_rate=round(delivery_success_rate, 2),
                engagement=engagement_metrics,
                performance=performance_metrics,
                breakdowns={
                    "by_type": type_breakdown,
                    "by_priority": priority_breakdown,
                    "by_channel": channel_breakdown,
                },
                generated_at=datetime.utcnow().isoformat(),
            )

            # Cache metrics
            await self.redis.set_json(cache_key, metrics, self.cache_ttl)

            return metrics

        except Exception as e:
            logger.error(f"Failed to get system metrics: {e}")
            return {
                "error": str(e),
                "generated_at": datetime.utcnow().isoformat(),
            }

    async def get_user_analytics(
        self, user_id: int, period_days: int = 30
    ) -> Union[UserAnalyticsData, dict[str, Union[int, str]]]:
        """Get analytics for a specific user.

        Args:
            user_id: User ID to analyze
            period_days: Number of days to analyze

        Returns:
            User analytics dictionary
        """
        try:
            # Check cache first
            cache_key = f"{self.user_metrics_key_prefix}{user_id}:{period_days}"
            cached_analytics = await self.redis.get_json(cache_key)
            if cached_analytics:
                return cast(
                    "Union[UserAnalyticsData, dict[str, Union[int, str]]]",
                    cached_analytics,
                )

            cutoff_date = datetime.utcnow() - timedelta(days=period_days)

            # Get user notification history
            stmt = (
                select(NotificationHistory)
                .where(
                    and_(
                        NotificationHistory.user_id == user_id,
                        NotificationHistory.first_delivery_at >= cutoff_date,
                    )
                )
                .order_by(desc(NotificationHistory.first_delivery_at))
            )

            result = await self.session.execute(stmt)
            history = result.scalars().all()

            if not history:
                return UserAnalyticsData(
                    user_id=user_id,
                    period_days=period_days,
                    engagement={
                        "total_notifications": 0,
                        "read_notifications": 0,
                        "clicked_notifications": 0,
                        "read_rate": 0.0,
                        "click_rate": 0.0,
                        "click_through_rate": 0.0,
                        "average_response_hours": 0.0,
                    },
                    preferences={
                        "by_type": {},
                        "by_channel": {},
                    },
                    activity_patterns=ActivityPatterns(
                        most_active_hours=[],
                        most_active_days=[],
                        hourly_distribution={},
                        daily_distribution={},
                    ),
                    generated_at=datetime.utcnow().isoformat(),
                    no_data=True,
                )

            # Calculate user-specific metrics
            total_notifications = len(history)
            read_notifications = sum(1 for record in history if record.read_at)
            clicked_notifications = sum(1 for record in history if record.clicked_at)

            # Calculate engagement rates
            read_rate = (
                (read_notifications / total_notifications) * 100
                if total_notifications > 0
                else 0
            )
            click_rate = (
                (clicked_notifications / total_notifications) * 100
                if total_notifications > 0
                else 0
            )
            click_through_rate = (
                (clicked_notifications / read_notifications) * 100
                if read_notifications > 0
                else 0
            )

            # Calculate average response times
            response_times: list[float] = []
            for record in history:
                if record.read_at:
                    response_time = (
                        record.read_at - record.first_delivery_at
                    ).total_seconds() / 3600
                    response_times.append(response_time)

            avg_response_time = (
                sum(response_times) / len(response_times) if response_times else 0
            )

            # Get type and channel preferences
            type_preferences = await self._analyze_user_type_preferences(history)
            channel_effectiveness = await self._analyze_user_channel_effectiveness(
                history
            )

            # Activity patterns
            activity_patterns = await self._analyze_user_activity_patterns(history)

            analytics = UserAnalyticsData(
                user_id=user_id,
                period_days=period_days,
                engagement={
                    "total_notifications": total_notifications,
                    "read_notifications": read_notifications,
                    "clicked_notifications": clicked_notifications,
                    "read_rate": round(read_rate, 2),
                    "click_rate": round(click_rate, 2),
                    "click_through_rate": round(click_through_rate, 2),
                    "average_response_hours": round(avg_response_time, 2),
                },
                preferences={
                    "by_type": type_preferences,
                    "by_channel": channel_effectiveness,
                },
                activity_patterns=activity_patterns,
                generated_at=datetime.utcnow().isoformat(),
            )

            # Cache analytics
            await self.redis.set_json(cache_key, analytics, self.cache_ttl)

            return analytics

        except Exception as e:
            logger.error(f"Failed to get user analytics for user {user_id}: {e}")
            return {"error": str(e), "user_id": user_id}

    async def get_performance_report(
        self, period_days: int = 7
    ) -> Union[PerformanceReportData, dict[str, str]]:
        """Generate detailed performance report.

        Args:
            period_days: Number of days to analyze

        Returns:
            Performance report dictionary
        """
        try:
            # Check cache
            cache_key = f"{self.performance_report_key_prefix}{period_days}"
            cached_report = await self.redis.get_json(cache_key)
            if cached_report:
                return cast(
                    "Union[PerformanceReportData, dict[str, str]]", cached_report
                )

            cutoff_date = datetime.utcnow() - timedelta(days=period_days)

            # Delivery performance
            delivery_performance = await self._analyze_delivery_performance(cutoff_date)

            # Error analysis
            error_analysis = await self._analyze_delivery_errors(cutoff_date)

            # Performance trends
            performance_trends = await self._analyze_performance_trends(cutoff_date)

            # Channel reliability
            channel_reliability = await self._analyze_channel_reliability(cutoff_date)

            report = PerformanceReportData(
                period_days=period_days,
                delivery_performance=delivery_performance,
                error_analysis=error_analysis,
                performance_trends=performance_trends,
                channel_reliability=channel_reliability,
                generated_at=datetime.utcnow().isoformat(),
            )

            # Cache report
            await self.redis.set_json(cache_key, report, self.cache_ttl * 2)

            return report

        except Exception as e:
            logger.error(f"Failed to generate performance report: {e}")
            return {"error": str(e)}

    async def get_engagement_report(
        self, period_days: int = 30
    ) -> Union[EngagementReportData, dict[str, str]]:
        """Generate engagement analysis report.

        Args:
            period_days: Number of days to analyze

        Returns:
            Engagement report dictionary
        """
        try:
            cache_key = f"{self.engagement_report_key_prefix}{period_days}"
            cached_report = await self.redis.get_json(cache_key)
            if cached_report:
                return cast(
                    "Union[EngagementReportData, dict[str, str]]", cached_report
                )

            cutoff_date = datetime.utcnow() - timedelta(days=period_days)

            # Overall engagement metrics
            overall_engagement = await self._calculate_overall_engagement(cutoff_date)

            # Time-based engagement patterns
            hourly_engagement = await self._analyze_hourly_engagement(cutoff_date)
            daily_engagement = await self._analyze_daily_engagement(cutoff_date)

            # Content engagement by type
            content_engagement = await self._analyze_content_engagement(cutoff_date)

            # User segments
            user_segments = await self._segment_users_by_engagement(cutoff_date)

            report = EngagementReportData(
                period_days=period_days,
                overall_engagement=overall_engagement,
                time_patterns={
                    "hourly": hourly_engagement,
                    "daily": daily_engagement,
                },
                content_engagement=content_engagement,
                user_segments=user_segments,
                generated_at=datetime.utcnow().isoformat(),
            )

            # Cache report
            await self.redis.set_json(cache_key, report, self.cache_ttl * 3)

            return report

        except Exception as e:
            logger.error(f"Failed to generate engagement report: {e}")
            return {"error": str(e)}

    async def track_notification_event(
        self,
        notification_id: int,
        event_type: str,
        user_id: int,
        metadata: Optional[dict[str, Union[str, int, float]]] = None,
    ) -> bool:
        """Track a notification event for analytics.

        Args:
            notification_id: Notification ID
            event_type: Type of event (sent, delivered, read, clicked, failed)
            user_id: User ID
            metadata: Additional event metadata

        Returns:
            True if tracking successful
        """
        try:
            event_data: dict[
                str, Union[int, str, float, dict[str, Union[str, int, float]]]
            ] = {
                "notification_id": notification_id,
                "event_type": event_type,
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": metadata or {},
            }

            # Store event in Redis for real-time analytics
            event_key = f"analytics:events:{int(datetime.utcnow().timestamp())}"
            await self.redis.lpush(event_key, json.dumps(event_data))
            await self.redis.expire(event_key, 86400)  # 24 hours

            logger.info(
                f"Tracked event {event_type} for notification {notification_id}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to track notification event: {e}")
            return False

    async def _count_total_notifications(self, cutoff_date: datetime) -> int:
        """Count total notifications since cutoff date."""
        stmt = select(func.count(Notification.id)).where(
            Notification.created_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def _count_delivered_notifications(self, cutoff_date: datetime) -> int:
        """Count successfully delivered notifications."""
        stmt = select(func.count(DeliveryLog.id)).where(
            and_(
                DeliveryLog.started_at >= cutoff_date,
                DeliveryLog.status == DeliveryStatus.DELIVERED,
                DeliveryLog.success,  # Explicit comparison
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def _count_failed_notifications(self, cutoff_date: datetime) -> int:
        """Count failed notifications."""
        stmt = select(func.count(DeliveryLog.id)).where(
            and_(
                DeliveryLog.started_at >= cutoff_date,
                not DeliveryLog.success,  # Explicit comparison
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def _calculate_engagement_metrics(
        self, cutoff_date: datetime
    ) -> dict[str, Union[float, int]]:
        """Calculate overall engagement metrics."""
        stmt = select(NotificationHistory).where(
            NotificationHistory.first_delivery_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        history = result.scalars().all()

        if not history:
            return {
                "total_notifications": 0,
                "read_notifications": 0,
                "clicked_notifications": 0,
                "read_rate": 0,
                "click_rate": 0,
            }

        total = len(history)
        read_count = sum(1 for record in history if record.read_at)
        clicked_count = sum(1 for record in history if record.clicked_at)

        return {
            "total_notifications": total,
            "read_notifications": read_count,
            "clicked_notifications": clicked_count,
            "read_rate": round((read_count / total) * 100, 2) if total > 0 else 0,
            "click_rate": round((clicked_count / total) * 100, 2) if total > 0 else 0,
        }

    async def _calculate_performance_metrics(
        self, cutoff_date: datetime
    ) -> NotificationPerformance:
        """Calculate performance metrics."""
        stmt = select(DeliveryLog).where(DeliveryLog.started_at >= cutoff_date)
        result = await self.session.execute(stmt)
        logs = result.scalars().all()

        if not logs:
            return NotificationPerformance(
                average_delivery_time_ms=0,
                delivery_success_rate=0,
                performance_score=0,
                total_delivery_attempts=0,
            )

        delivery_times: list[float] = [
            float(log.delivery_time_ms)
            for log in logs
            if log.delivery_time_ms is not None
        ]
        avg_delivery_time = (
            sum(delivery_times) / len(delivery_times) if delivery_times else 0
        )

        # Calculate performance score (0-100)
        # Based on delivery success rate and speed
        success_count = sum(1 for log in logs if log.success)
        success_rate = (success_count / len(logs)) * 100 if logs else 0

        # Target: <100ms delivery time
        speed_score = max(
            0, 100 - (avg_delivery_time / 10)
        )  # Penalty for each 10ms over 100ms
        performance_score = (success_rate + speed_score) / 2

        return NotificationPerformance(
            average_delivery_time_ms=round(avg_delivery_time, 2),
            delivery_success_rate=round(success_rate, 2),
            performance_score=round(performance_score, 2),
            total_delivery_attempts=len(logs),
        )

    async def _get_notification_type_breakdown(
        self, cutoff_date: datetime
    ) -> NotificationTypeBreakdown:
        """Get breakdown by notification type."""
        stmt = (
            select(
                Notification.type,
                func.count(Notification.id).label("count"),
            )
            .where(Notification.created_at >= cutoff_date)
            .group_by(Notification.type)
        )
        result = await self.session.execute(stmt)
        return {str(row.type): int(row.count) for row in result}

    async def _get_priority_breakdown(self, cutoff_date: datetime) -> PriorityBreakdown:
        """Get breakdown by notification priority."""
        stmt = (
            select(
                Notification.priority,
                func.count(Notification.id).label("count"),
            )
            .where(Notification.created_at >= cutoff_date)
            .group_by(Notification.priority)
        )
        result = await self.session.execute(stmt)
        return {str(row.priority): int(row.count) for row in result}

    async def _get_channel_performance(
        self, cutoff_date: datetime
    ) -> ChannelPerformanceDict:
        """Get performance by channel."""
        stmt = select(DeliveryLog).where(DeliveryLog.started_at >= cutoff_date)
        result = await self.session.execute(stmt)
        logs = result.scalars().all()

        # Define proper structure for channel stats
        class ChannelStats:
            def __init__(self) -> None:
                self.total: int = 0
                self.successful: int = 0
                self.failed: int = 0
                self.delivery_times: list[float] = []

        channel_stats: dict[str, ChannelStats] = {}
        for log in logs:
            if log.channel not in channel_stats:
                channel_stats[log.channel] = ChannelStats()

            stats = channel_stats[log.channel]
            stats.total += 1
            if log.success:
                stats.successful += 1
            else:
                stats.failed += 1

            if log.delivery_time_ms:
                stats.delivery_times.append(float(log.delivery_time_ms))

        # Convert to proper ChannelPerformanceStats
        final_channel_stats: ChannelPerformanceDict = {}
        for channel, stats in channel_stats.items():
            success_rate = (
                (stats.successful / stats.total) * 100 if stats.total > 0 else 0
            )
            avg_delivery_time = (
                sum(stats.delivery_times) / len(stats.delivery_times)
                if stats.delivery_times
                else 0
            )

            final_channel_stats[channel] = ChannelPerformanceStats(
                total=stats.total,
                successful=stats.successful,
                failed=stats.failed,
                success_rate=round(success_rate, 2),
                average_delivery_time_ms=round(avg_delivery_time, 2),
                delivery_times=[],  # Not included in final output
            )

        return final_channel_stats

    async def _analyze_user_type_preferences(
        self, history: Sequence[NotificationHistory]
    ) -> TypePreferenceDict:
        """Analyze user preferences by notification type."""
        type_stats: dict[str, dict[str, Union[int, float]]] = {}
        for record in history:
            if record.type not in type_stats:
                type_stats[record.type] = {"total": 0, "read": 0, "clicked": 0}

            # Type narrowing
            current_stats = type_stats[record.type]
            current_stats["total"] = cast("int", current_stats["total"]) + 1
            if record.read_at:
                current_stats["read"] = cast("int", current_stats["read"]) + 1
            if record.clicked_at:
                current_stats["clicked"] = cast("int", current_stats["clicked"]) + 1

        # Calculate rates
        for stats in type_stats.values():
            total = cast("int", stats["total"])
            read = cast("int", stats["read"])
            clicked = cast("int", stats["clicked"])

            stats["read_rate"] = (read / total) * 100 if total > 0 else 0
            stats["click_rate"] = (clicked / total) * 100 if total > 0 else 0

        return cast("TypePreferenceDict", type_stats)

    async def _analyze_user_channel_effectiveness(
        self, history: Sequence[NotificationHistory]
    ) -> ChannelEffectivenessDict:
        """Analyze channel effectiveness for user."""
        channel_stats: dict[str, dict[str, Union[int, float]]] = {}
        for record in history:
            for channel in record.channels_sent:
                if channel not in channel_stats:
                    channel_stats[channel] = {"total": 0, "engaged": 0}

                # Type narrowing
                current_stats = channel_stats[channel]
                current_stats["total"] = cast("int", current_stats["total"]) + 1
                if record.read_at or record.clicked_at:
                    current_stats["engaged"] = cast("int", current_stats["engaged"]) + 1

        # Calculate effectiveness rates
        for stats in channel_stats.values():
            total = cast("int", stats["total"])
            engaged = cast("int", stats["engaged"])
            stats["engagement_rate"] = (engaged / total) * 100 if total > 0 else 0

        return cast("ChannelEffectivenessDict", channel_stats)

    async def _analyze_user_activity_patterns(
        self, history: Sequence[NotificationHistory]
    ) -> ActivityPatterns:
        """Analyze user activity patterns."""
        hour_activity: dict[int, int] = {}
        day_activity: dict[str, int] = {}

        for record in history:
            if record.read_at:
                hour = record.read_at.hour
                day = record.read_at.strftime("%A")

                hour_activity[hour] = hour_activity.get(hour, 0) + 1
                day_activity[day] = day_activity.get(day, 0) + 1

        return ActivityPatterns(
            most_active_hours=sorted(
                hour_activity.items(), key=lambda x: x[1], reverse=True
            )[:3],
            most_active_days=sorted(
                day_activity.items(), key=lambda x: x[1], reverse=True
            )[:3],
            hourly_distribution=hour_activity,
            daily_distribution=day_activity,
        )

    async def _analyze_delivery_performance(
        self, cutoff_date: datetime
    ) -> DeliveryPerformance:
        """Analyze detailed delivery performance."""
        stmt = select(DeliveryLog).where(DeliveryLog.started_at >= cutoff_date)
        result = await self.session.execute(stmt)
        logs = result.scalars().all()

        if not logs:
            return DeliveryPerformance(
                total_deliveries=0,
                average_delivery_time_ms=0,
                performance_distribution={},
                deliveries_with_timing=0,
                no_data=True,
            )

        # Performance distribution
        performance_buckets: dict[str, int] = {
            "excellent": 0,  # <50ms
            "good": 0,  # 50-100ms
            "fair": 0,  # 100-200ms
            "poor": 0,  # >200ms
        }

        total_time = 0
        count_with_time = 0

        for log in logs:
            if log.delivery_time_ms:
                total_time += log.delivery_time_ms
                count_with_time += 1

                if log.delivery_time_ms < 50:
                    performance_buckets["excellent"] += 1
                elif log.delivery_time_ms < 100:
                    performance_buckets["good"] += 1
                elif log.delivery_time_ms < 200:
                    performance_buckets["fair"] += 1
                else:
                    performance_buckets["poor"] += 1

        avg_time = total_time / count_with_time if count_with_time > 0 else 0

        return DeliveryPerformance(
            total_deliveries=len(logs),
            average_delivery_time_ms=round(avg_time, 2),
            performance_distribution=performance_buckets,
            deliveries_with_timing=count_with_time,
            no_data=False,
        )

    async def _analyze_delivery_errors(
        self, cutoff_date: datetime
    ) -> DeliveryErrorAnalysis:
        """Analyze delivery errors."""
        stmt = select(DeliveryLog).where(
            and_(
                DeliveryLog.started_at >= cutoff_date,
                not DeliveryLog.success,
            )
        )
        result = await self.session.execute(stmt)
        failed_logs = result.scalars().all()

        if not failed_logs:
            return DeliveryErrorAnalysis(
                total_failures=0,
                failure_rate=0.0,
                error_types={},
                errors_by_channel={},
                no_failures=True,
            )

        error_types: dict[str, int] = {}
        channel_errors: dict[str, int] = {}

        for log in failed_logs:
            # Categorize errors
            error_message = log.error_message or "Unknown error"
            error_key = error_message[:50]  # First 50 chars
            error_types[error_key] = error_types.get(error_key, 0) + 1

            # Channel-specific errors
            channel_errors[log.channel] = channel_errors.get(log.channel, 0) + 1

        return DeliveryErrorAnalysis(
            total_failures=len(failed_logs),
            failure_rate=round(
                (
                    len(failed_logs)
                    / (
                        len(failed_logs)
                        + await self._count_delivered_notifications(cutoff_date)
                    )
                )
                * 100,
                2,
            ),
            error_types=dict(
                sorted(error_types.items(), key=lambda item: item[1], reverse=True)[:10]
            ),
            errors_by_channel=channel_errors,
            no_failures=False,
        )

    async def _analyze_performance_trends(
        self, _cutoff_date: datetime
    ) -> PerformanceTrends:
        """Analyze performance trends over time."""
        # This would be more complex in a real implementation
        # For now, return a simple structure
        return PerformanceTrends(
            trend_analysis="daily_trends",
            message="Performance trend analysis requires time-series aggregation",
        )

    async def _analyze_channel_reliability(
        self, cutoff_date: datetime
    ) -> dict[str, ChannelReliabilityStats]:
        """Analyze channel reliability."""
        stmt = select(DeliveryLog).where(DeliveryLog.started_at >= cutoff_date)
        result = await self.session.execute(stmt)
        logs = result.scalars().all()

        channel_stats: dict[str, dict[str, Union[int, float]]] = {}
        for log in logs:
            if log.channel not in channel_stats:
                channel_stats[log.channel] = {
                    "total": 0,
                    "successful": 0,
                }

            channel_stats[log.channel]["total"] += 1
            if log.success:
                channel_stats[log.channel]["successful"] += 1

        # Calculate final stats
        final_channel_stats: dict[str, ChannelReliabilityStats] = {}
        for channel, stats in channel_stats.items():
            total = int(stats["total"])
            successful = int(stats["successful"])

            reliability_score = (successful / total) * 100 if total > 0 else 0.0

            # Get average delivery time for this channel
            channel_logs: list[DeliveryLog] = [
                log
                for log in logs
                if log.channel == channel and log.delivery_time_ms is not None
            ]
            if channel_logs:
                delivery_times = [
                    float(log.delivery_time_ms)
                    for log in channel_logs
                    if log.delivery_time_ms is not None
                ]
                avg_time = sum(delivery_times) / len(delivery_times)
            else:
                avg_time = 0.0

            final_channel_stats[channel] = ChannelReliabilityStats(
                total=total,
                successful=successful,
                reliability_score=reliability_score,
                avg_time=avg_time,
            )

        return final_channel_stats

    async def _calculate_overall_engagement(
        self, cutoff_date: datetime
    ) -> dict[str, Union[float, int]]:
        """Calculate overall engagement metrics."""
        return await self._calculate_engagement_metrics(cutoff_date)

    async def _analyze_hourly_engagement(
        self, cutoff_date: datetime
    ) -> HourlyEngagementDict:
        """Analyze engagement by hour of day."""
        stmt = select(NotificationHistory).where(
            NotificationHistory.first_delivery_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        history = result.scalars().all()

        hourly_engagement: dict[str, float] = {}
        for record in history:
            if record.read_at:
                hour = str(record.first_delivery_at.hour)
                hourly_engagement[hour] = hourly_engagement.get(hour, 0) + 1

        # Convert to percentages
        total = sum(hourly_engagement.values())
        if total > 0:
            hourly_engagement = {
                hour: (count / total) * 100 for hour, count in hourly_engagement.items()
            }

        return hourly_engagement

    async def _analyze_daily_engagement(
        self, cutoff_date: datetime
    ) -> DailyEngagementDict:
        """Analyze engagement by day of week."""
        stmt = select(NotificationHistory).where(
            NotificationHistory.first_delivery_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        history = result.scalars().all()

        daily_engagement: dict[str, float] = {}
        for record in history:
            if record.read_at:
                day = record.first_delivery_at.strftime("%A")
                daily_engagement[day] = daily_engagement.get(day, 0) + 1

        # Convert to percentages
        total = sum(daily_engagement.values())
        if total > 0:
            daily_engagement = {
                day: (count / total) * 100 for day, count in daily_engagement.items()
            }

        return daily_engagement

    async def _analyze_content_engagement(
        self, cutoff_date: datetime
    ) -> ContentStatsDict:
        """Analyze engagement by content type."""
        stmt = select(NotificationHistory).where(
            NotificationHistory.first_delivery_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        history = result.scalars().all()

        content_stats: ContentStatsDict = {}
        for record in history:
            if record.type not in content_stats:
                content_stats[record.type] = {
                    "total": 0,
                    "read": 0,
                    "clicked": 0,
                    "read_rate": 0.0,
                    "click_rate": 0.0,
                }

            content_stats[record.type]["total"] += 1
            if record.read_at:
                content_stats[record.type]["read"] += 1
            if record.clicked_at:
                content_stats[record.type]["clicked"] += 1

        # Calculate rates
        for stats in content_stats.values():
            if stats["total"] > 0:
                stats["read_rate"] = (stats["read"] / stats["total"]) * 100
                stats["click_rate"] = (stats["clicked"] / stats["total"]) * 100

        return content_stats

    async def _segment_users_by_engagement(
        self, cutoff_date: datetime
    ) -> UserSegmentation:
        """Segment users by engagement level."""
        stmt = select(NotificationHistory).where(
            NotificationHistory.first_delivery_at >= cutoff_date
        )
        result = await self.session.execute(stmt)
        history = result.scalars().all()

        user_engagement: dict[int, dict[str, int]] = {}
        for record in history:
            if record.user_id not in user_engagement:
                user_engagement[record.user_id] = {"total": 0, "engaged": 0}

            user_engagement[record.user_id]["total"] += 1
            if record.read_at or record.clicked_at:
                user_engagement[record.user_id]["engaged"] += 1

        # Segment users
        highly_engaged = 0
        moderately_engaged = 0
        lowly_engaged = 0
        disengaged = 0

        for user_stats in user_engagement.values():
            if user_stats["total"] > 0:
                engagement_rate = (user_stats["engaged"] / user_stats["total"]) * 100
                if engagement_rate > 80:
                    highly_engaged += 1
                elif engagement_rate > 40:
                    moderately_engaged += 1
                elif engagement_rate > 10:
                    lowly_engaged += 1
                else:
                    disengaged += 1

        return UserSegmentation(
            highly_engaged=highly_engaged,
            moderately_engaged=moderately_engaged,
            lowly_engaged=lowly_engaged,
            disengaged=disengaged,
        )
