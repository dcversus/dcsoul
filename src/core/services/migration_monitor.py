import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import (
    Optional,
    TypedDict,
    Union,
    cast,
)

from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.services.migration_enhanced import EnhancedMigrationService
from src.core.services.migration_validator import MigrationValidator

logger = logging.getLogger(__name__)

"""Migration monitoring and alerting service.

This service provides real-time monitoring of the migration system
with health checks, alerts, and performance tracking."""


# Type definitions with strict typing and proper structure
class HealthEntry(TypedDict):
    """Health monitoring entry with timestamp and metrics."""

    timestamp: datetime
    health_score: int
    execution_time: float
    status: str


class AlertBase(TypedDict):
    """Base alert type with common fields."""

    type: str
    timestamp: datetime
    severity: str


class HealthScoreAlert(AlertBase):
    """Alert for low health score."""

    health_score: int
    threshold: int


class PerformanceAlert(AlertBase):
    """Alert for slow performance."""

    execution_time: float
    threshold: float


class MigrationChainAlert(AlertBase):
    """Alert for migration chain issues."""

    heads: list[str]


class MissingTablesAlert(AlertBase):
    """Alert for missing database tables."""

    missing_tables: list[str]


class DependencyIssuesAlert(AlertBase):
    """Alert for dependency issues."""

    issues: list[dict[str, str]]


class HealthCheckErrorAlert(AlertBase):
    """Alert for health check errors."""

    error: str


# Union type for all alert types
Alert = Union[
    HealthScoreAlert,
    PerformanceAlert,
    MigrationChainAlert,
    MissingTablesAlert,
    DependencyIssuesAlert,
    HealthCheckErrorAlert,
]

# Type aliases for complex callback signatures
AlertCallback = Callable[[Alert], None]

# Type alias for nested dictionary values
NestedValue = Union[str, int, float, bool, dict[str, object], list[object]]

# Type alias for comprehensive check results
CheckResults = dict[str, NestedValue]


class MigrationMonitor:
    """Real-time migration system monitoring."""

    def __init__(
        self,
        engine: AsyncEngine,
        check_interval: int = 300,  # 5 minutes
        alert_threshold: int = 75,  # Health score threshold
        performance_threshold: float = 5.0,  # seconds
    ) -> None:
        self.engine = engine
        self.service = EnhancedMigrationService(engine)
        self.validator = MigrationValidator(engine)
        self.check_interval: int = check_interval
        self.alert_threshold: int = alert_threshold
        self.performance_threshold: float = performance_threshold

        # Monitoring state
        self._monitoring: bool = False
        self._last_check: Optional[datetime] = None
        self._health_history: list[HealthEntry] = []
        self._alerts: list[Alert] = []
        self._callbacks: list[AlertCallback] = []

    def add_alert_callback(self, callback: AlertCallback) -> None:
        """Add a callback for alert notifications."""
        self._callbacks.append(callback)

    def remove_alert_callback(self, callback: AlertCallback) -> None:
        """Remove an alert callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    async def start_monitoring(self) -> None:
        """Start continuous monitoring."""
        if self._monitoring:
            logger.warning("Monitoring is already running")
            return

        self._monitoring = True
        logger.info(
            f"🔍 Starting migration monitoring (interval: {self.check_interval}s)"
        )

        # PERF203: try-except within loop is acceptable for continuous monitoring
        # ruff: noqa: PERF203
        while self._monitoring:
            try:
                await self._perform_health_check()
                await asyncio.sleep(self.check_interval)
            except Exception as e:
                logger.error(f"❌ Monitoring error: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retrying

    async def stop_monitoring(self) -> None:
        """Stop continuous monitoring."""
        self._monitoring = False
        logger.info("🛑 Migration monitoring stopped")

    async def _perform_health_check(self) -> None:
        """Perform a health check and update monitoring state."""
        start_time: datetime = datetime.utcnow()

        try:
            # Get comprehensive health check
            results = await self.service.comprehensive_migration_check()
            results_dict: CheckResults = results if isinstance(results, dict) else {}

            # Calculate metrics
            validation = self._get_nested_value(results_dict, ["validation"])
            health_score: int = 0
            if isinstance(validation, dict):
                health_score_val = validation.get("health_score", 0)
                health_score = (
                    int(health_score_val)
                    if isinstance(health_score_val, (int, float))
                    else 0
                )
            execution_time_val = results_dict.get("execution_time", 0)
            execution_time: float = (
                float(execution_time_val)
                if isinstance(execution_time_val, (int, float))
                else 0.0
            )

            # Update monitoring state
            self._last_check = start_time
            status_val = self._get_nested_value(
                results_dict, ["validation", "summary", "status"]
            )
            status: str = status_val if isinstance(status_val, str) else "UNKNOWN"

            health_entry: HealthEntry = {
                "timestamp": start_time,
                "health_score": health_score,
                "execution_time": execution_time,
                "status": status,
            }
            self._health_history.append(health_entry)

            # Keep only last 100 entries
            if len(self._health_history) > 100:
                self._health_history = self._health_history[-100:]

            # Check for alerts
            await self._check_for_alerts(results_dict, health_score, execution_time)

            # Log status
            if health_score >= 90:
                logger.info(f"✅ Migration system healthy: {health_score}/100")
            elif health_score >= self.alert_threshold:
                logger.warning(
                    f"⚠️ Migration system needs attention: {health_score}/100"
                )
            else:
                logger.error(f"❌ Migration system critical: {health_score}/100")

        except Exception as e:
            logger.error(f"❌ Health check failed: {e}")
            error_alert: HealthCheckErrorAlert = {
                "type": "HEALTH_CHECK_ERROR",
                "timestamp": start_time,
                "error": str(e),
                "severity": "HIGH",
            }
            await self._send_alert(error_alert)

    def _get_nested_value(self, data: CheckResults, keys: list[str]) -> NestedValue:
        """Safely get nested dictionary value."""
        current: NestedValue = data
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return ""
        return current

    async def _check_for_alerts(
        self, results: CheckResults, health_score: int, execution_time: float
    ) -> None:
        """Check for alert conditions and send notifications."""
        alerts: list[Alert] = []

        # Health score alerts
        if health_score < self.alert_threshold:
            severity: str = "HIGH" if health_score < 50 else "MEDIUM"
            alert: HealthScoreAlert = {
                "type": "HEALTH_SCORE_LOW",
                "timestamp": datetime.utcnow(),
                "health_score": health_score,
                "threshold": self.alert_threshold,
                "severity": severity,
            }
            alerts.append(alert)

        # Performance alerts
        if execution_time > self.performance_threshold:
            perf_alert: PerformanceAlert = {
                "type": "SLOW_PERFORMANCE",
                "timestamp": datetime.utcnow(),
                "execution_time": execution_time,
                "threshold": self.performance_threshold,
                "severity": "MEDIUM",
            }
            alerts.append(perf_alert)

        # Migration chain issues
        migration_chain = self._get_nested_value(
            results, ["validation", "migration_chain"]
        )
        if isinstance(migration_chain, dict) and migration_chain.get(
            "branches_detected"
        ):
            chain_heads = migration_chain.get("heads", [])
            chain_alert: MigrationChainAlert = {
                "type": "MIGRATION_CHAIN_BRANCHING",
                "timestamp": datetime.utcnow(),
                "heads": list(chain_heads)
                if isinstance(chain_heads, (list, tuple))
                else [],
                "severity": "HIGH",
            }
            alerts.append(chain_alert)

        # Missing tables
        db_tables = self._get_nested_value(results, ["validation", "database_tables"])
        missing_tables_raw: object = (
            db_tables.get("missing_tables", []) if isinstance(db_tables, dict) else []
        )
        missing_tables: list[object] = (
            list(missing_tables_raw)
            if isinstance(missing_tables_raw, (list, tuple))
            else []
        )
        if missing_tables:
            tables_alert: MissingTablesAlert = {
                "type": "MISSING_TABLES",
                "timestamp": datetime.utcnow(),
                "missing_tables": [str(item) for item in missing_tables],
                "severity": "HIGH",
            }
            alerts.append(tables_alert)

        # Dependency issues
        dependencies = self._get_nested_value(results, ["validation", "dependencies"])
        dependency_issues_raw: object = (
            dependencies.get("dependency_issues", [])
            if isinstance(dependencies, dict)
            else []
        )
        dependency_issues: list[object] = (
            list(dependency_issues_raw)
            if isinstance(dependency_issues_raw, (list, tuple))
            else []
        )
        if dependency_issues:
            processed_issues: list[dict[str, str]] = []
            for item in dependency_issues:
                if isinstance(item, dict):
                    processed_issues.append({str(k): str(v) for k, v in item.items()})
                else:
                    processed_issues.append({"description": str(item)})

            dep_alert: DependencyIssuesAlert = {
                "type": "DEPENDENCY_ISSUES",
                "timestamp": datetime.utcnow(),
                "issues": processed_issues,
                "severity": "MEDIUM",
            }
            alerts.append(dep_alert)

        # Send alerts
        for alert_item in alerts:
            await self._send_alert(alert_item)

    async def _send_alert(self, alert: Alert) -> None:
        """Send alert to all registered callbacks."""
        self._alerts.append(alert)

        # Keep only last 100 alerts
        if len(self._alerts) > 100:
            self._alerts = self._alerts[-100:]

        # PERF203: try-except within loop is acceptable for callback processing
        # ruff: noqa: PERF203
        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(alert)
                else:
                    callback(alert)
            except Exception as e:
                logger.error(f"❌ Alert callback error: {e}")

    def get_monitoring_status(self) -> dict[str, Union[bool, int, Optional[str]]]:
        """Get current monitoring status."""
        return {
            "monitoring": self._monitoring,
            "last_check": self._last_check.isoformat() if self._last_check else None,
            "check_interval": self.check_interval,
            "alert_threshold": self.alert_threshold,
            "health_history_size": len(self._health_history),
            "alerts_count": len(self._alerts),
            "callbacks_count": len(self._callbacks),
        }

    def get_health_history(self, hours: int = 24) -> list[HealthEntry]:
        """Get health history for specified hours."""
        cutoff: datetime = datetime.utcnow() - timedelta(hours=hours)
        return [entry for entry in self._health_history if entry["timestamp"] > cutoff]

    def get_recent_alerts(self, hours: int = 24) -> list[Alert]:
        """Get recent alerts for specified hours."""
        cutoff: datetime = datetime.utcnow() - timedelta(hours=hours)
        return [alert for alert in self._alerts if alert["timestamp"] > cutoff]

    def get_health_summary(self, hours: int = 24) -> dict[str, Union[int, float, str]]:
        """Get health summary for specified hours."""
        history: list[HealthEntry] = self.get_health_history(hours)

        if not history:
            return {
                "period_hours": hours,
                "data_points": 0,
                "avg_health_score": 0.0,
                "min_health_score": 0,
                "max_health_score": 0,
                "avg_execution_time": 0.0,
                "trend": "NO_DATA",
            }

        health_scores: list[Union[int, float]] = [
            entry["health_score"]
            for entry in history
            if isinstance(entry["health_score"], (int, float))
        ]
        execution_times: list[Union[int, float]] = [
            entry["execution_time"]
            for entry in history
            if isinstance(entry["execution_time"], (int, float))
        ]

        # Calculate trend
        trend: str
        if len(health_scores) >= 2:
            recent_avg: float = sum(health_scores[-5:]) / min(5, len(health_scores))
            earlier_avg: float = sum(health_scores[:5]) / min(5, len(health_scores))
            trend = "IMPROVING" if recent_avg > earlier_avg else "DECLINING"
        else:
            trend = "INSUFFICIENT_DATA"

        return {
            "period_hours": hours,
            "data_points": len(history),
            "avg_health_score": sum(health_scores) / len(health_scores)
            if health_scores
            else 0.0,
            "min_health_score": min(health_scores) if health_scores else 0,
            "max_health_score": max(health_scores) if health_scores else 0,
            "avg_execution_time": sum(execution_times) / len(execution_times)
            if execution_times
            else 0.0,
            "trend": trend,
        }

    async def generate_monitoring_report(self) -> str:
        """Generate comprehensive monitoring report."""
        monitoring_status: dict[str, Union[bool, int, Optional[str]]] = (
            self.get_monitoring_status()
        )
        health_summary_24h: dict[str, Union[int, float, str]] = self.get_health_summary(
            24
        )
        health_summary_7d: dict[str, Union[int, float, str]] = self.get_health_summary(
            168
        )  # 7 days
        recent_alerts: list[Alert] = self.get_recent_alerts(24)

        report: list[str] = [
            "MIGRATION SYSTEM MONITORING REPORT",
            "=" * 50,
            f"Generated at: {datetime.utcnow().isoformat()}",
            "",
            "MONITORING STATUS:",
            "-" * 20,
            f"Monitoring Active: {'Yes' if monitoring_status['monitoring'] else 'No'}",
            f"Last Check: {monitoring_status['last_check'] or 'Never'}",
            f"Check Interval: {monitoring_status['check_interval']} seconds",
            f"Alert Threshold: {monitoring_status['alert_threshold']}%",
            "",
            "HEALTH SUMMARY (24 HOURS):",
            "-" * 30,
            f"Data Points: {health_summary_24h['data_points']}",
            f"Average Health: {float(health_summary_24h['avg_health_score']):.1f}/100",
            f"Health Range: {health_summary_24h['min_health_score']}-{health_summary_24h['max_health_score']}/100",
            f"Average Execution Time: {float(health_summary_24h['avg_execution_time']):.2f}s",
            f"Trend: {health_summary_24h['trend']}",
            "",
            "HEALTH SUMMARY (7 DAYS):",
            "-" * 25,
            f"Data Points: {health_summary_7d['data_points']}",
            f"Average Health: {float(health_summary_7d['avg_health_score']):.1f}/100",
            f"Health Range: {health_summary_7d['min_health_score']}-{health_summary_7d['max_health_score']}/100",
            f"Average Execution Time: {float(health_summary_7d['avg_execution_time']):.2f}s",
            f"Trend: {health_summary_7d['trend']}",
            "",
            "RECENT ALERTS (24 HOURS):",
            "-" * 30,
        ]

        if recent_alerts:
            for alert in recent_alerts:
                timestamp: str = alert["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
                report.append(f"{timestamp} [{alert['severity']}] {alert['type']}")

                alert_type: str = alert["type"]
                if alert_type == "HEALTH_SCORE_LOW":
                    health_alert = cast("HealthScoreAlert", alert)
                    report.append(
                        f"  Health: {health_alert['health_score']}% (threshold: {health_alert['threshold']}%)"
                    )
                elif alert_type == "SLOW_PERFORMANCE":
                    perf_alert = cast("PerformanceAlert", alert)
                    report.append(
                        f"  Time: {perf_alert['execution_time']:.2f}s (threshold: {perf_alert['threshold']}s)"
                    )
                elif alert_type == "MISSING_TABLES":
                    tables_alert = cast("MissingTablesAlert", alert)
                    report.append(
                        f"  Tables: {', '.join(tables_alert['missing_tables'])}"
                    )
                elif alert_type == "MIGRATION_CHAIN_BRANCHING":
                    chain_alert = cast("MigrationChainAlert", alert)
                    report.append(f"  Heads: {', '.join(chain_alert['heads'])}")
                elif alert_type == "DEPENDENCY_ISSUES":
                    dep_alert = cast("DependencyIssuesAlert", alert)
                    report.append(f"  Issues: {len(dep_alert['issues'])}")
                elif alert_type == "HEALTH_CHECK_ERROR":
                    error_alert = cast("HealthCheckErrorAlert", alert)
                    report.append(f"  Error: {error_alert['error']}")

                report.append("")
        else:
            report.append("No alerts in the last 24 hours")

        report.extend(
            [
                "RECOMMENDATIONS:",
                "-" * 15,
            ]
        )

        recommendations: list[str] = []
        avg_health = health_summary_24h["avg_health_score"]
        if isinstance(avg_health, (int, float)) and avg_health < 75:
            recommendations.append("⚠️ Average health score is below optimal level")

        if len(recent_alerts) > 10:
            recommendations.append(
                "🚨 High number of alerts detected - investigate system issues"
            )

        avg_execution_time = health_summary_24h["avg_execution_time"]
        if isinstance(avg_execution_time, (int, float)) and avg_execution_time > 3.0:
            recommendations.append("⏱️ Migration checks are taking longer than expected")

        if not monitoring_status["monitoring"]:
            recommendations.append("🛑 Monitoring is not active - consider enabling it")

        if not recommendations:
            recommendations.append("✅ System operating normally")

        report.extend(recommendations)

        return "\n".join(report)


# Example alert callback implementations
async def console_alert_callback(alert: Alert) -> None:
    """Simple console alert callback."""
    timestamp: str = alert["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
    severity: str = alert["severity"]
    alert_type: str = alert["type"]

    print(f"\n🚨 MIGRATION ALERT [{severity}] {timestamp}")
    print(f"   Type: {alert_type}")

    if alert_type == "HEALTH_SCORE_LOW":
        health_alert = cast("HealthScoreAlert", alert)
        print(
            f"   Health: {health_alert['health_score']}% (threshold: {health_alert['threshold']}%)"
        )
    elif alert_type == "SLOW_PERFORMANCE":
        perf_alert = cast("PerformanceAlert", alert)
        print(
            f"   Time: {perf_alert['execution_time']:.2f}s (threshold: {perf_alert['threshold']}s)"
        )
    elif alert_type == "MISSING_TABLES":
        tables_alert = cast("MissingTablesAlert", alert)
        print(f"   Tables: {', '.join(tables_alert['missing_tables'])}")

    print()


async def file_alert_callback(alert: Alert) -> None:
    """File-based alert callback."""
    timestamp: str = alert["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
    alert_type: str = alert["type"]

    alert_line: str = f"{timestamp} [{alert['severity']}] {alert_type}: "

    if alert_type == "HEALTH_SCORE_LOW":
        health_alert = cast("HealthScoreAlert", alert)
        alert_line += (
            f"Health {health_alert['health_score']}% < {health_alert['threshold']}%"
        )
    elif alert_type == "SLOW_PERFORMANCE":
        perf_alert = cast("PerformanceAlert", alert)
        alert_line += (
            f"Time {perf_alert['execution_time']:.2f}s > {perf_alert['threshold']}s"
        )
    elif alert_type == "MISSING_TABLES":
        tables_alert = cast("MissingTablesAlert", alert)
        alert_line += f"Missing tables: {', '.join(tables_alert['missing_tables'])}"
    else:
        alert_line += str(alert)

    try:
        with Path("migration_alerts.log").open("a", encoding="utf-8") as f:
            f.write(alert_line + "\n")
    except Exception as e:
        logger.error(f"Failed to write alert to file: {e}")


# Export functions and type definitions
__all__ = [
    "Alert",
    "DependencyIssuesAlert",
    "HealthCheckErrorAlert",
    "HealthEntry",
    "HealthScoreAlert",
    "MigrationChainAlert",
    "MigrationMonitor",
    "MissingTablesAlert",
    "PerformanceAlert",
    "console_alert_callback",
    "file_alert_callback",
]
