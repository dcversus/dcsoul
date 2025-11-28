"""Comprehensive Prometheus Metrics Service for DCMAIDBot

Tracks all internal statistics including:
- Token usage (total, per session, per user)
- Tool call statistics and response times
- Message counts and user engagement
- System performance metrics
- Status endpoint data
"""

import asyncio
import contextlib
import json
import logging
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, TypedDict, cast

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
)

from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

logger = logging.getLogger(__name__)


# TypedDict definitions for metrics data
class SessionMetrics(TypedDict, total=False):
    """Session metrics data structure."""

    tokens: int
    messages: int
    tools_used: set
    start_time: datetime


class UserMetrics(TypedDict, total=False):
    """User metrics data structure."""

    tokens: int
    messages: int
    last_active: datetime


class MetricData(TypedDict, total=False):
    """Generic metric data structure for Redis storage."""

    timestamp: str
    # Can be extended with specific fields


@dataclass
class TokenUsage:
    """Track token usage metrics"""

    total_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0


@dataclass
class ToolMetrics:
    """Track tool execution metrics"""

    calls: int = 0
    errors: int = 0
    total_time: float = 0.0
    min_time: float = float("inf")
    max_time: float = 0.0
    last_used: Optional[datetime] = None


@dataclass
class MessageMetrics:
    """Track message statistics"""

    total_sent: int = 0
    total_received: int = 0
    users_messaged: set = field(default_factory=set)
    dms_sent: int = 0
    group_messages: int = 0


@dataclass
class ResponseTimeMetrics:
    """Track response time statistics"""

    samples: deque = field(default_factory=lambda: deque(maxlen=1000))
    total_samples: int = 0
    avg_time: float = 0.0
    min_time: float = float("inf")
    max_time: float = 0.0


class PrometheusMetricsService:
    """Comprehensive Prometheus metrics collection service"""

    def __init__(self, redis_service: RedisService) -> None:
        self.redis = redis_service
        self.registry = CollectorRegistry()

        # Internal metrics storage
        self._token_usage: defaultdict[str, TokenUsage] = defaultdict(TokenUsage)
        self._tool_metrics: defaultdict[str, ToolMetrics] = defaultdict(ToolMetrics)
        self._message_metrics: MessageMetrics = MessageMetrics()
        self._response_times: defaultdict[str, ResponseTimeMetrics] = defaultdict(
            ResponseTimeMetrics
        )
        self._session_metrics: defaultdict[str, SessionMetrics] = defaultdict(
            lambda: {
                "tokens": 0,
                "messages": 0,
                "tools_used": set(),
                "start_time": datetime.now(timezone.utc),
            }
        )
        self._user_metrics: defaultdict[int, UserMetrics] = defaultdict(
            lambda: {
                "tokens": 0,
                "messages": 0,
                "last_active": datetime.now(timezone.utc),
            }
        )

        # System metrics
        self._start_time: datetime = datetime.now(timezone.utc)
        self._last_status_check: Optional[datetime] = None
        self._status_data: dict[str, JSONValue] = {}

        # Initialize Prometheus metrics
        self._init_prometheus_metrics()

        # Background tasks
        self._background_task: Optional[asyncio.Task[None]] = None
        self._system_metrics_update_task: Optional[asyncio.Task[None]] = None

    def _init_prometheus_metrics(self) -> None:
        """Initialize all Prometheus metric collectors"""

        # Token usage metrics
        self.tokens_total = Counter(
            "dcmaidbot_tokens_total",
            "Total number of tokens processed",
            ["type", "model", "user_id", "session_id"],
            registry=self.registry,
        )

        self.tokens_per_session = Gauge(
            "dcmaidbot_tokens_per_session",
            "Tokens used per session",
            ["session_id"],
            registry=self.registry,
        )

        self.tokens_per_user = Gauge(
            "dcmaidbot_tokens_per_user",
            "Tokens used per user",
            ["user_id"],
            registry=self.registry,
        )

        # Tool call metrics
        self.tool_calls_total = Counter(
            "dcmaidbot_tool_calls_total",
            "Total number of tool calls",
            ["tool_name", "status"],
            registry=self.registry,
        )

        self.tool_call_duration = Histogram(
            "dcmaidbot_tool_call_duration_seconds",
            "Time spent executing tools",
            ["tool_name"],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0],
            registry=self.registry,
        )

        # Message metrics
        self.messages_total = Counter(
            "dcmaidbot_messages_total",
            "Total number of messages",
            ["direction", "type"],  # direction: sent/received, type: dm/group
            registry=self.registry,
        )

        self.active_users_total = Gauge(
            "dcmaidbot_active_users_total",
            "Number of active users",
            ["timeframe"],  # timeframe: hourly/daily/weekly
            registry=self.registry,
        )

        self.unique_users_messaged = Gauge(
            "dcmaidbot_unique_users_messaged_total",
            "Total unique users messaged",
            registry=self.registry,
        )

        # Response time metrics
        self.response_time = Histogram(
            "dcmaidbot_response_time_seconds",
            "Response time for bot interactions",
            ["type"],  # response type: general/tool/llm
            buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
            registry=self.registry,
        )

        self.response_time_per_tool = Histogram(
            "dcmaidbot_response_time_per_tool_seconds",
            "Response time per tool",
            ["tool_name"],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
            registry=self.registry,
        )

        # System metrics
        self.uptime_seconds = Gauge(
            "dcmaidbot_uptime_seconds", "Bot uptime in seconds", registry=self.registry
        )

        self.system_health = Gauge(
            "dcmaidbot_system_health",
            "Overall system health percentage",
            registry=self.registry,
        )

        self.database_connected = Gauge(
            "dcmaidbot_database_connected",
            "Database connection status (1=connected, 0=disconnected)",
            registry=self.registry,
        )

        self.redis_connected = Gauge(
            "dcmaidbot_redis_connected",
            "Redis connection status (1=connected, 0=disconnected)",
            registry=self.registry,
        )

        # Status metrics
        self.status_info = Info(
            "dcmaidbot_status_info", "Bot status information", registry=self.registry
        )

        self.memory_usage_bytes = Gauge(
            "dcmaidbot_memory_usage_bytes",
            "Memory usage in bytes",
            ["type"],  # memory type: rss/vms/heap
            registry=self.registry,
        )

        # LLM specific metrics
        self.llm_calls_total = Counter(
            "dcmaidbot_llm_calls_total",
            "Total LLM API calls",
            ["model", "status"],
            registry=self.registry,
        )

        self.llm_response_time = Histogram(
            "dcmaidbot_llm_response_time_seconds",
            "LLM response time",
            ["model"],
            buckets=[0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 60.0],
            registry=self.registry,
        )

        # Error metrics
        self.errors_total = Counter(
            "dcmaidbot_errors_total",
            "Total number of errors",
            ["type", "component"],
            registry=self.registry,
        )

        # Performance metrics
        self.request_rate = Gauge(
            "dcmaidbot_requests_per_second",
            "Current request rate",
            registry=self.registry,
        )

        self.longest_response_time = Gauge(
            "dcmaidbot_longest_response_time_seconds",
            "Longest response time recorded",
            ["type"],
            registry=self.registry,
        )

    async def record_token_usage(
        self,
        tokens: int,
        token_type: str,  # input/output/total
        model: str,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """Record token usage metrics"""

        # Update internal tracking
        if user_id:
            user_metrics = self._user_metrics[user_id]
            user_metrics["tokens"] += tokens
            self.tokens_per_user.labels(user_id=str(user_id)).set(
                cast("float", user_metrics["tokens"])
            )

        if session_id:
            session_metrics = self._session_metrics[session_id]
            session_metrics["tokens"] += tokens
            self.tokens_per_session.labels(session_id=session_id).set(
                cast("float", session_metrics["tokens"])
            )

        # Update Prometheus counter
        self.tokens_total.labels(
            type=token_type,
            model=model,
            user_id=str(user_id) if user_id else "unknown",
            session_id=session_id or "unknown",
        ).inc(tokens)

        # Store in Redis for persistence
        await self._store_metric(
            "tokens",
            {
                "tokens": tokens,
                "type": token_type,
                "model": model,
                "user_id": user_id,
                "session_id": session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def record_tool_call(
        self,
        tool_name: str,
        duration: float,
        success: bool = True,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """Record tool execution metrics"""

        status = "success" if success else "error"

        # Update internal tracking
        metrics = self._tool_metrics[tool_name]
        metrics.calls += 1
        if not success:
            metrics.errors += 1
        metrics.total_time += duration
        metrics.min_time = min(metrics.min_time, duration)
        metrics.max_time = max(metrics.max_time, duration)
        metrics.last_used = datetime.now(timezone.utc)

        # Update Prometheus metrics
        self.tool_calls_total.labels(tool_name=tool_name, status=status).inc()
        self.tool_call_duration.labels(tool_name=tool_name).observe(duration)
        self.response_time_per_tool.labels(tool_name=tool_name).observe(duration)

        # Track longest response time
        current_longest = cast(
            "float", self.longest_response_time.labels(type="tool")._value.get()
        )
        if duration > current_longest:
            self.longest_response_time.labels(type="tool").set(duration)

        # Store in Redis
        await self._store_metric(
            "tool_call",
            {
                "tool_name": tool_name,
                "duration": duration,
                "success": success,
                "user_id": user_id,
                "session_id": session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def record_message(
        self,
        direction: str,  # sent/received
        message_type: str,  # dm/group
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """Record message metrics"""

        # Update internal tracking
        if direction == "sent":
            self._message_metrics.total_sent += 1
            if message_type == "dm":
                self._message_metrics.dms_sent += 1
            else:
                self._message_metrics.group_messages += 1
            if user_id:
                self._message_metrics.users_messaged.add(user_id)
                self.unique_users_messaged.set(
                    len(self._message_metrics.users_messaged)
                )
        else:
            self._message_metrics.total_received += 1

        # Update Prometheus
        self.messages_total.labels(direction=direction, type=message_type).inc()

        # Update session metrics
        if session_id:
            self._session_metrics[session_id]["messages"] += 1

        # Update user metrics
        if user_id:
            user_metrics = self._user_metrics[user_id]
            user_metrics["messages"] += 1
            user_metrics["last_active"] = datetime.now(timezone.utc)

        # Store in Redis
        await self._store_metric(
            "message",
            {
                "direction": direction,
                "type": message_type,
                "user_id": user_id,
                "session_id": session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def record_response_time(
        self,
        response_time: float,
        response_type: str = "general",  # general/tool/llm
        tool_name: Optional[str] = None,
    ) -> None:
        """Record response time metrics"""

        # Update internal tracking
        tracker = self._response_times[response_type]
        tracker.samples.append(response_time)
        tracker.total_samples += 1
        tracker.avg_time = sum(tracker.samples) / len(tracker.samples)
        tracker.min_time = min(tracker.min_time, response_time)
        tracker.max_time = max(tracker.max_time, response_time)

        # Update Prometheus
        self.response_time.labels(type=response_type).observe(response_time)

        # Track longest response time
        current_longest = cast(
            "float", self.longest_response_time.labels(type=response_type)._value.get()
        )
        if response_time > current_longest:
            self.longest_response_time.labels(type=response_type).set(response_time)

        # Store in Redis
        await self._store_metric(
            "response_time",
            {
                "response_time": response_time,
                "type": response_type,
                "tool_name": tool_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def record_llm_call(
        self, model: str, response_time: float, tokens_used: int, success: bool = True
    ) -> None:
        """Record LLM-specific metrics"""

        status = "success" if success else "error"

        # Update Prometheus
        self.llm_calls_total.labels(model=model, status=status).inc()
        self.llm_response_time.labels(model=model).observe(response_time)

        # Record token usage
        await self.record_token_usage(
            tokens=tokens_used, token_type="total", model=model
        )

    async def record_error(
        self, error_type: str, component: str, error_message: Optional[str] = None
    ) -> None:
        """Record error metrics"""

        self.errors_total.labels(type=error_type, component=component).inc()

        # Store in Redis for debugging
        await self._store_metric(
            "error",
            {
                "type": error_type,
                "component": component,
                "message": error_message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def update_status_metrics(self, status_data: dict[str, JSONValue]) -> None:
        """Update metrics from status endpoint data"""

        self._status_data = status_data
        self._last_status_check = datetime.now(timezone.utc)

        # Update system health if available
        if "health" in status_data:
            health_percentage = status_data["health"]
            if isinstance(health_percentage, (int, float)):
                self.system_health.set(health_percentage)

        # Update status info
        self.status_info.info(
            {
                "version": str(status_data.get("version", "unknown")),
                "uptime": str(status_data.get("uptime", "unknown")),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

        # Store in Redis
        await self._store_metric(
            "status",
            {"data": status_data, "timestamp": datetime.now(timezone.utc).isoformat()},
        )

    async def update_connection_status(
        self, db_connected: bool, redis_connected: bool
    ) -> None:
        """Update connection status metrics"""

        self.database_connected.set(1 if db_connected else 0)
        self.redis_connected.set(1 if redis_connected else 0)

    async def update_system_metrics(self) -> None:
        """Update system-wide metrics"""

        # Update uptime
        uptime = (datetime.now(timezone.utc) - self._start_time).total_seconds()
        self.uptime_seconds.set(uptime)

        # Calculate active users (users active in last hour/day/week)
        now = datetime.now(timezone.utc)
        hourly_active = 0
        daily_active = 0
        weekly_active = 0

        for metrics in self._user_metrics.values():
            last_active = metrics["last_active"]
            if (now - last_active).total_seconds() < 3600:  # 1 hour
                hourly_active += 1
            if (now - last_active).total_seconds() < 86400:  # 1 day
                daily_active += 1
            if (now - last_active).total_seconds() < 604800:  # 1 week
                weekly_active += 1

        self.active_users_total.labels(timeframe="hourly").set(hourly_active)
        self.active_users_total.labels(timeframe="daily").set(daily_active)
        self.active_users_total.labels(timeframe="weekly").set(weekly_active)

        # Calculate request rate (requests per second over last minute)
        recent_messages = await self._get_recent_message_count(60)  # Last 60 seconds
        self.request_rate.set(recent_messages / 60.0)

    async def _store_metric(self, metric_type: str, data: dict[str, JSONValue]) -> None:
        """Store metric data in Redis"""
        try:
            key = f"metrics:{metric_type}:{int(time.time())}"
            await self.redis.setex(key, 86400, json.dumps(data))  # Keep for 24 hours
        except Exception as e:
            logger.error(f"Failed to store metric in Redis: {e}")

    async def _get_recent_message_count(self, _seconds: int) -> int:
        """Get message count from last N seconds"""
        try:
            # This would typically query a message log or database
            # For now, return based on internal tracking
            return self._message_metrics.total_sent
        except Exception as e:
            logger.error(f"Failed to get recent message count: {e}")
            return 0

    async def get_metrics_summary(self) -> dict[str, JSONValue]:
        """Get a summary of all metrics"""

        return {
            "tokens": {
                "total": sum(t.total_tokens for t in self._token_usage.values()),
                "by_user": {str(k): v["tokens"] for k, v in self._user_metrics.items()},
                "by_session": {
                    k: v["tokens"] for k, v in self._session_metrics.items()
                },
            },
            "tools": {
                "total_calls": sum(t.calls for t in self._tool_metrics.values()),
                "by_tool": {
                    name: {
                        "calls": t.calls,
                        "errors": t.errors,
                        "avg_time": t.total_time / t.calls if t.calls > 0 else 0,
                        "min_time": t.min_time if t.min_time != float("inf") else 0,
                        "max_time": t.max_time,
                        "last_used": t.last_used.isoformat() if t.last_used else None,
                    }
                    for name, t in self._tool_metrics.items()
                },
            },
            "messages": {
                "total_sent": self._message_metrics.total_sent,
                "total_received": self._message_metrics.total_received,
                "unique_users_messaged": len(self._message_metrics.users_messaged),
                "dms_sent": self._message_metrics.dms_sent,
                "group_messages": self._message_metrics.group_messages,
            },
            "response_times": {
                "general": {
                    "avg": self._response_times["general"].avg_time,
                    "min": self._response_times["general"].min_time,
                    "max": self._response_times["general"].max_time,
                    "samples": self._response_times["general"].total_samples,
                }
            },
            "users": {
                "total_active": len(self._user_metrics),
                "by_user": {
                    str(k): {
                        "tokens": v["tokens"],
                        "messages": v["messages"],
                        "last_active": v["last_active"].isoformat(),
                    }
                    for k, v in self._user_metrics.items()
                },
            },
            "system": {
                "uptime_seconds": (
                    datetime.now(timezone.utc) - self._start_time
                ).total_seconds(),
                "start_time": self._start_time.isoformat(),
                "last_status_check": self._last_status_check.isoformat()
                if self._last_status_check
                else None,
                "status_data": self._status_data,
            },
        }

    def generate_prometheus_metrics(self) -> str:
        """Generate Prometheus metrics output"""

        # Update system metrics before generating
        # Note: This is a fire-and-forget call in sync context
        with contextlib.suppress(RuntimeError):
            # No event loop running, skip system metrics update
            loop = asyncio.get_event_loop()
            task = loop.create_task(self.update_system_metrics())
            # Store reference to prevent RUF006 error - fire-and-forget task
            self._system_metrics_update_task = task

        # Generate metrics
        return generate_latest(self.registry).decode("utf-8")

    async def start_background_updates(self) -> None:
        """Start background task for updating metrics"""

        async def update_loop() -> None:
            while True:
                try:
                    await self.update_system_metrics()
                    await asyncio.sleep(60)  # Update every minute
                except Exception as e:
                    # PERF203: Exception handling inside while loop is intentional for background monitoring
                    # We want to continue updating metrics even if individual iterations fail
                    logger.error(f"Error in metrics update loop: {e}")
                    await asyncio.sleep(60)

        self._background_task = asyncio.create_task(update_loop())

    async def stop(self) -> None:
        """Stop the metrics service"""

        if self._background_task:
            self._background_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._background_task


# Global metrics instance
_metrics_service: Optional[PrometheusMetricsService] = None


def get_metrics_service() -> Optional[PrometheusMetricsService]:
    """Get the global metrics service instance"""
    return _metrics_service


def init_metrics_service(redis_service: RedisService) -> PrometheusMetricsService:
    """Initialize the global metrics service"""
    global _metrics_service
    _metrics_service = PrometheusMetricsService(redis_service)
    return _metrics_service
