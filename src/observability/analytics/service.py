"""Analytics service for tracking bot usage and performance metrics.

This is a stub implementation that provides the interface expected
by the rest of the application without requiring external dependencies.
"""

import logging
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


class AnalyticsMetrics:
    """Stub metrics collector that mimics prometheus metrics."""

    def __init__(self):
        self.counters = defaultdict(int)
        self.histograms = defaultdict(list)
        self.gauges = defaultdict(float)

    def labels(self, **_kwargs):
        """Return a labeled metric collector."""
        return self

    def inc(self) -> None:
        """Increment counter."""
        self.counters[str(self)] += 1

    def observe(self, value: float) -> None:
        """Observe a histogram value."""
        self.histograms[str(self)].append(value)

    def set(self, value: float) -> None:
        """Set gauge value."""
        self.gauges[str(self)] = value


class AnalyticsService:
    """Analytics service stub implementation.

    Provides the same interface as the full analytics service
    but stores data in memory without external dependencies.
    """

    def __init__(self):
        """Initialize analytics service."""
        self.enabled = True
        self.start_time = time.time()
        self.command_counts = defaultdict(int)
        self.message_counts = defaultdict(int)
        self.error_counts = defaultdict(int)
        self.recent_events = deque(maxlen=1000)

        # Metrics stubs
        self.metrics = AnalyticsMetrics()
        self.metrics.commands = AnalyticsMetrics()
        self.metrics.messages = AnalyticsMetrics()
        self.metrics.errors = AnalyticsMetrics()
        self.metrics.message_processing_time = AnalyticsMetrics()

    def track_command(self, command: str, status: str = "success") -> None:
        """Track a command execution.

        Args:
            command: Command name
            status: Execution status (success/error)
        """
        if not self.enabled:
            return

        key = f"{command}:{status}"
        self.command_counts[key] += 1
        self.metrics.commands.labels(command=command, status=status).inc()

        self._log_event(
            "command",
            {
                "command": command,
                "status": status,
                "timestamp": datetime.now().isoformat(),
            },
        )

    def track_message(self, message_type: str, status: str = "success") -> None:
        """Track a message.

        Args:
            message_type: Type of message
            status: Processing status
        """
        if not self.enabled:
            return

        key = f"{message_type}:{status}"
        self.message_counts[key] += 1
        self.metrics.messages.labels(type=message_type, status=status).inc()

        self._log_event(
            "message",
            {
                "type": message_type,
                "status": status,
                "timestamp": datetime.now().isoformat(),
            },
        )

    def track_error(self, error_type: str, context: str = "") -> None:
        """Track an error occurrence.

        Args:
            error_type: Type of error
            context: Additional context about the error
        """
        if not self.enabled:
            return

        self.error_counts[error_type] += 1
        self.metrics.errors.labels(type=error_type, context=context).inc()

        self._log_event(
            "error",
            {
                "type": error_type,
                "context": context,
                "timestamp": datetime.now().isoformat(),
            },
        )

    def track_processing_time(self, operation: str, duration: float) -> None:
        """Track operation processing time.

        Args:
            operation: Operation name
            duration: Duration in seconds
        """
        if not self.enabled:
            return

        self.metrics.message_processing_time.labels(operation=operation).observe(
            duration
        )

        self._log_event(
            "timing",
            {
                "operation": operation,
                "duration": duration,
                "timestamp": datetime.now().isoformat(),
            },
        )

    def get_stats(self) -> dict[str, Any]:
        """Get analytics statistics.

        Returns:
            Dictionary containing analytics statistics.
        """
        return {
            "enabled": self.enabled,
            "uptime_seconds": time.time() - self.start_time,
            "command_counts": dict(self.command_counts),
            "message_counts": dict(self.message_counts),
            "error_counts": dict(self.error_counts),
            "total_events": len(self.recent_events),
        }

    def _log_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Log an analytics event.

        Args:
            event_type: Type of event
            data: Event data
        """
        event = {
            "type": event_type,
            "data": data,
            "timestamp": datetime.now().isoformat(),
        }
        self.recent_events.append(event)

        # Log to standard logger for debugging
        logger.debug(f"Analytics event: {event_type} - {data}")


# Create global analytics instance
analytics = AnalyticsService()
