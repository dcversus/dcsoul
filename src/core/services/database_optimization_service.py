"""
Database query optimization service with performance monitoring and indexing strategies.

This service provides comprehensive database optimization capabilities including:
- Query performance analysis
- Indexing recommendations
- Connection pool optimization
- Query pattern analysis
- Slow query detection and optimization
- Database health monitoring"""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Optional, Union

from sqlalchemy import text
from sqlalchemy.engine.row import Row
from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.types.shared_types import JSONValue
from src.infrastructure.database.service import engine

if TYPE_CHECKING:
    from sqlalchemy.engine import CursorResult

import re


class QueryComplexity(Enum):
    """Query complexity levels."""

    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    VERY_COMPLEX = "very_complex"


@dataclass
class QueryMetrics:
    """Metrics for a specific query."""

    query: str
    execution_time_ms: float
    rows_returned: int
    complexity: QueryComplexity
    timestamp: float
    cache_hits: int = 0
    index_usage: Optional[str] = None


@dataclass
class IndexRecommendation:
    """Index optimization recommendation."""

    table_name: str
    column_name: str
    index_type: str
    estimated_improvement: str
    priority: str  # HIGH, MEDIUM, LOW
    current_query_count: int


@dataclass
class DatabaseHealthMetrics:
    """Database health and performance metrics."""

    connection_pool_status: dict[str, JSONValue]  # Pool metrics have mixed types
    slow_query_count: int
    avg_query_time_ms: float
    table_sizes: dict[str, int]  # Table name -> row count
    index_usage_stats: dict[str, float]  # Index type -> usage percentage
    memory_usage_mb: float


class DatabaseOptimizationService:
    """Database optimization service with performance monitoring."""

    def __init__(self, db_engine: AsyncEngine) -> None:
        """Initialize database optimization service.

        Args:
            db_engine: SQLAlchemy async engine
        """
        self.engine = db_engine
        self.query_history: list[QueryMetrics] = []
        self.index_recommendations: list[IndexRecommendation] = []
        self.performance_thresholds: dict[str, int] = {
            "slow_query_ms": 1000,  # Queries > 1s are considered slow
            "complex_query_ms": 500,  # Complex queries > 500ms need review
            "pool_utilization_warning": 80,  # 80% pool utilization warning
            "table_size_warning_mb": 1000,  # 1GB table size warning
        }

    async def analyze_query_performance(
        self, query: str, params: Optional[dict[str, object]] = None
    ) -> QueryMetrics:
        """Analyze query performance and record metrics.

        Args:
            query: SQL query to analyze
            params: Query parameters

        Returns:
            Query performance metrics
        """
        start_time = time.time()

        try:
            async with self.engine.connect() as conn:
                # Execute EXPLAIN ANALYZE for performance analysis
                explain_query = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}"
                explain_result: CursorResult[Row] = await conn.execute(
                    text(explain_query), params or {}
                )
                row: Optional[Row] = explain_result.fetchone()
                if row is None:
                    raise RuntimeError("EXPLAIN query returned no results")
                explain_data = row[0]

                # Execute actual query
                result: CursorResult[Row] = await conn.execute(
                    text(query), params or {}
                )
                rows: Sequence[Row] = result.fetchall()

            execution_time_ms = (time.time() - start_time) * 1000

            # Parse EXPLAIN data for insights
            complexity = self._determine_query_complexity(query, explain_data)
            index_usage = self._extract_index_usage(explain_data)

            metrics = QueryMetrics(
                query=query,
                execution_time_ms=execution_time_ms,
                rows_returned=len(rows),
                complexity=complexity,
                timestamp=time.time(),
                index_usage=index_usage,
            )

            # Store metrics for analysis
            self.query_history.append(metrics)
            if len(self.query_history) > 1000:  # Keep last 1000 queries
                self.query_history = self.query_history[-1000:]

            return metrics

        except Exception as e:
            return QueryMetrics(
                query=query,
                execution_time_ms=(time.time() - start_time) * 1000,
                rows_returned=0,
                complexity=QueryComplexity.SIMPLE,
                timestamp=time.time(),
                cache_hits=0,
                index_usage=f"ERROR: {e!s}",
            )

    def _determine_query_complexity(
        self, query: str, explain_data: JSONValue
    ) -> QueryComplexity:
        """Determine query complexity based on query structure and execution plan.

        Args:
            query: SQL query
            explain_data: EXPLAIN ANALYZE results

        Returns:
            Query complexity level
        """
        query_lower = query.lower()

        # Count complex operations
        join_count = query_lower.count("join")
        subquery_count = query_lower.count("select") - 1  # -1 for main query
        aggregate_count = sum(
            1
            for func in ["sum(", "count(", "avg(", "max(", "min("]
            if func in query_lower
        )
        window_count = query_lower.count("over (")

        # Check execution plan complexity
        if explain_data:
            plan = explain_data[0] if isinstance(explain_data, list) else explain_data
            total_cost = self._extract_total_cost(plan)
            planning_time = self._extract_planning_time(plan)

            if total_cost > 100000 or planning_time > 10:
                return QueryComplexity.VERY_COMPLEX
            elif total_cost > 10000 or planning_time > 5:
                return QueryComplexity.COMPLEX

        # Rule-based complexity determination
        if join_count >= 4 or subquery_count >= 3 or window_count >= 2:
            return QueryComplexity.VERY_COMPLEX
        elif join_count >= 2 or subquery_count >= 1 or aggregate_count >= 3:
            return QueryComplexity.COMPLEX
        elif join_count >= 1 or aggregate_count >= 1:
            return QueryComplexity.MODERATE
        else:
            return QueryComplexity.SIMPLE

    def _extract_index_usage(self, explain_data: JSONValue) -> Optional[str]:
        """Extract index usage information from EXPLAIN data.

        Args:
            explain_data: EXPLAIN ANALYZE results

        Returns:
            Index usage information
        """
        if not explain_data:
            return None

        try:
            plan = explain_data[0] if isinstance(explain_data, list) else explain_data
            plan_str = str(plan).lower()

            if "index scan" in plan_str:
                return "INDEX_SCAN"
            elif "index only scan" in plan_str:
                return "INDEX_ONLY_SCAN"
            elif "bitmap heap scan" in plan_str:
                return "BITMAP_SCAN"
            elif "seq scan" in plan_str:
                return "SEQ_SCAN"
            else:
                return "UNKNOWN"
        except (IndexError, TypeError, AttributeError):
            return "PARSING_ERROR"

    def _extract_total_cost(self, plan: JSONValue) -> float:
        """Extract total cost from execution plan.

        Args:
            plan: Execution plan

        Returns:
            Total cost estimate
        """
        try:
            if isinstance(plan, dict):
                return float(plan.get("Total Cost", 0))
            elif isinstance(plan, list) and plan:
                return self._extract_total_cost(plan[0])
            return 0.0
        except (AttributeError, TypeError, ValueError):
            return 0.0

    def _extract_planning_time(self, plan: JSONValue) -> float:
        """Extract planning time from execution plan.

        Args:
            plan: Execution plan

        Returns:
            Planning time in milliseconds
        """
        try:
            if isinstance(plan, dict):
                return float(plan.get("Planning Time", 0)) * 1000  # Convert to ms
            elif isinstance(plan, list) and plan:
                return self._extract_planning_time(plan[0])
            return 0.0
        except (AttributeError, TypeError, ValueError):
            return 0.0

    async def get_connection_pool_metrics(self) -> dict[str, JSONValue]:
        """Get comprehensive connection pool metrics.

        Returns:
            Connection pool status and metrics
        """
        pool = self.engine.pool

        if not pool:
            return {"status": "no_pool"}

        def get_size() -> int:
            return getattr(pool, "size", 0)()

        def get_checked_in() -> int:
            return getattr(pool, "checkedin", 0)()

        def get_checked_out() -> int:
            return getattr(pool, "checkedout", 0)()

        def get_overflow() -> int:
            return getattr(pool, "overflow", 0)()

        def get_invalid() -> int:
            return getattr(pool, "invalid", 0)()

        pool_size = get_size()
        checked_out = get_checked_out()

        return {
            "status": "active",
            "pool_size": pool_size,
            "checked_in": get_checked_in(),
            "checked_out": checked_out,
            "overflow": get_overflow(),
            "invalid": get_invalid(),
            "utilization_percent": (checked_out / max(1, pool_size) * 100),
        }

    async def analyze_slow_queries(
        self, time_window_minutes: int = 60
    ) -> list[QueryMetrics]:
        """Analyze slow queries within time window.

        Args:
            time_window_minutes: Time window in minutes

        Returns:
            List of slow query metrics
        """
        cutoff_time = time.time() - (time_window_minutes * 60)

        slow_queries = [
            metric
            for metric in self.query_history
            if (
                metric.timestamp > cutoff_time
                and metric.execution_time_ms
                > self.performance_thresholds["slow_query_ms"]
            )
        ]

        return sorted(slow_queries, key=lambda x: x.execution_time_ms, reverse=True)

    async def generate_index_recommendations(self) -> list[IndexRecommendation]:
        """Generate index optimization recommendations.

        Returns:
            List of index recommendations
        """
        recommendations = []

        # Analyze query patterns
        query_patterns = self._analyze_query_patterns()

        # Get table statistics
        table_stats = await self._get_table_statistics()

        for pattern in query_patterns:
            table_name = pattern["table"]
            columns = pattern["columns"]
            query_count = pattern["count"]
            avg_time = pattern["avg_time"]

            # Skip if table is too small
            table_size = table_stats.get(table_name, {}).get("row_count", 0)
            if table_size < 1000:
                continue

            # Generate recommendations based on query patterns
            if avg_time > self.performance_thresholds["complex_query_ms"]:
                for column in columns:
                    # Check if index already exists (simplified)
                    if not await self._index_exists(table_name, column):
                        priority = "HIGH" if avg_time > 1000 else "MEDIUM"

                        recommendation = IndexRecommendation(
                            table_name=table_name,
                            column_name=column,
                            index_type=self._determine_index_type(
                                column, pattern["query_type"]
                            ),
                            estimated_improvement=f"~{min(90, int(avg_time * 100 / avg_time))}% faster",
                            priority=priority,
                            current_query_count=query_count,
                        )
                        recommendations.append(recommendation)

        self.index_recommendations = recommendations
        return recommendations

    def _analyze_query_patterns(self) -> list[dict[str, Union[str, int, float]]]:
        """Analyze query patterns from history.

        Returns:
            List of query patterns with statistics
        """
        patterns = {}

        for metric in self.query_history:
            # Extract table and column information (simplified parsing)
            query_lower = metric.query.lower()

            # Find table names (basic pattern matching)
            tables = []
            if "from " in query_lower:
                from_part = query_lower.split("from ")[1].split()[0]
                tables.append(from_part)

            # Find WHERE clauses for column analysis
            columns = []
            if "where " in query_lower:
                where_part = (
                    query_lower.split("where ")[1]
                    .split("order by")[0]
                    .split("group by")[0]
                )
                # Extract column names from WHERE clause

                column_matches = re.findall(r"(\w+)\s*=", where_part)
                columns.extend(column_matches)

            query_type = (
                "SELECT"
                if "select" in query_lower
                else "INSERT"
                if "insert" in query_lower
                else "UPDATE"
            )

            for table in tables:
                key = f"{table}:{query_type}:{','.join(sorted(set(columns)))}"

                if key not in patterns:
                    patterns[key] = {
                        "table": table,
                        "columns": list(set(columns)),
                        "query_type": query_type,
                        "count": 0,
                        "total_time": 0,
                        "max_time": 0,
                        "min_time": float("inf"),
                    }

                patterns[key]["count"] += 1
                patterns[key]["total_time"] += metric.execution_time_ms
                patterns[key]["max_time"] = max(
                    patterns[key]["max_time"], metric.execution_time_ms
                )
                patterns[key]["min_time"] = min(
                    patterns[key]["min_time"], metric.execution_time_ms
                )

        # Calculate averages
        for pattern in patterns.values():
            pattern["avg_time"] = pattern["total_time"] / pattern["count"]

        return list(patterns.values())

    async def _get_table_statistics(self) -> dict[str, dict[str, int]]:
        """Get table statistics for optimization analysis.

        Returns:
            Dictionary with table statistics
        """
        table_stats: dict[str, dict[str, int]] = {}

        try:
            async with self.engine.connect() as conn:
                # Get table sizes
                result: CursorResult[Row] = await conn.execute(
                    text("""
                    SELECT
                        schemaname,
                        tablename,
                        n_tup_ins as inserts,
                        n_tup_upd as updates,
                        n_tup_del as deletes,
                        n_live_tup as live_rows,
                        n_dead_tup as dead_rows
                    FROM pg_stat_user_tables
                """)
                )

                for row in result:
                    table_name = str(row.tablename)
                    table_stats[table_name] = {
                        "row_count": int(row.live_rows or 0),
                        "dead_rows": int(row.dead_rows or 0),
                        "inserts": int(row.inserts or 0),
                        "updates": int(row.updates or 0),
                        "deletes": int(row.deletes or 0),
                    }

        except Exception as e:
            print(f"Warning: Could not get table statistics: {e}")

        return table_stats

    async def _index_exists(self, table_name: str, column_name: str) -> bool:
        """Check if an index exists for table column.

        Args:
            table_name: Table name
            column_name: Column name

        Returns:
            True if index exists
        """
        try:
            async with self.engine.connect() as conn:
                result: CursorResult[Row] = await conn.execute(
                    text("""
                    SELECT COUNT(*) as index_count
                    FROM pg_indexes
                    WHERE tablename = :table_name
                    AND indexdef LIKE :column_pattern
                """),
                    {
                        "table_name": table_name.lower(),
                        "column_pattern": f"%{column_name.lower()}%",
                    },
                )

                row: Optional[Row] = result.fetchone()
                if row is None:
                    return False
                count = row[0]
                return int(count) > 0

        except Exception:
            # If we can't check, assume no optimal index exists
            return False

    def _determine_index_type(self, column: str, _query_type: str) -> str:
        """Determine optimal index type based on usage pattern.

        Args:
            column: Column name
            query_type: Query type

        Returns:
            Recommended index type
        """
        if "id" in column.lower() or column.endswith("_id"):
            return "PRIMARY/BTREE"
        elif "created_at" in column.lower() or "updated_at" in column.lower():
            return "BTREE (time series)"
        elif "status" in column.lower() or "type" in column.lower():
            return "BTREE (low cardinality)"
        elif "text" in column.lower() or "description" in column.lower():
            return "GIN/GIST (full-text)"
        else:
            return "BTREE (default)"

    async def get_database_health_metrics(self) -> DatabaseHealthMetrics:
        """Get comprehensive database health metrics.

        Returns:
            Database health metrics
        """
        connection_pool = await self.get_connection_pool_metrics()

        # Calculate query metrics
        recent_queries = [
            q
            for q in self.query_history
            if time.time() - q.timestamp < 3600  # Last hour
        ]

        slow_queries = [
            q
            for q in recent_queries
            if q.execution_time_ms > self.performance_thresholds["slow_query_ms"]
        ]
        avg_query_time = (
            sum(q.execution_time_ms for q in recent_queries) / len(recent_queries)
            if recent_queries
            else 0
        )

        # Get table statistics
        table_stats = await self._get_table_statistics()

        # Calculate index usage
        index_usage = {}
        for query in self.query_history[-100:]:  # Last 100 queries
            if query.index_usage:
                index_usage[query.index_usage] = (
                    index_usage.get(query.index_usage, 0) + 1
                )

        total_indexed_queries = sum(index_usage.values())
        if total_indexed_queries > 0:
            index_usage = {
                k: (v / total_indexed_queries) * 100 for k, v in index_usage.items()
            }

        # Memory usage (simplified)
        memory_usage = (
            sum(table_stats.get(table, {}).get("row_count", 0) for table in table_stats)
            * 0.001
        )  # Rough estimate

        return DatabaseHealthMetrics(
            connection_pool_status=connection_pool,
            slow_query_count=len(slow_queries),
            avg_query_time_ms=avg_query_time,
            table_sizes=table_stats,
            index_usage_stats=index_usage,
            memory_usage_mb=memory_usage,
        )

    async def optimize_connection_pool(self) -> dict[str, JSONValue]:
        """Provide connection pool optimization recommendations.

        Returns:
            Pool optimization recommendations
        """
        pool_metrics = await self.get_connection_pool_metrics()
        recommendations = []

        utilization = pool_metrics.get("utilization_percent", 0)

        if utilization > 90:
            recommendations.append(
                "HIGH: Consider increasing pool_size - utilization > 90%"
            )
        elif utilization > 80:
            recommendations.append("MEDIUM: Monitor pool utilization - > 80%")

        if pool_metrics.get("overflow", 0) > 0:
            recommendations.append("HIGH: Increase max_overflow to handle peak loads")

        if pool_metrics.get("invalid", 0) > 0:
            recommendations.append("MEDIUM: Investigate invalid connections in pool")

        return {
            "current_metrics": pool_metrics,
            "recommendations": recommendations,
            "optimization_score": max(0, 100 - len(recommendations) * 20),
        }

    async def get_performance_summary(self) -> dict[str, JSONValue]:
        """Get comprehensive performance summary.

        Returns:
            Performance summary with recommendations
        """
        health_metrics = await self.get_database_health_metrics()
        pool_recommendations = await self.optimize_connection_pool()
        index_recommendations = await self.generate_index_recommendations()
        slow_queries = await self.analyze_slow_queries()

        # Calculate overall performance score
        pool_score = pool_recommendations["optimization_score"]
        query_score = max(0, 100 - min(50, len(slow_queries) * 10))
        index_score = max(0, 100 - min(30, len(index_recommendations) * 5))

        overall_score = (pool_score + query_score + index_score) / 3

        return {
            "overall_score": round(overall_score, 1),
            "health_metrics": health_metrics,
            "pool_optimization": pool_recommendations,
            "index_recommendations": index_recommendations,
            "slow_queries": slow_queries[:5],  # Top 5 slow queries
            "total_queries_analyzed": len(self.query_history),
            "performance_grade": self._calculate_performance_grade(overall_score),
        }

    def _calculate_performance_grade(self, score: float) -> str:
        """Calculate performance grade based on score.

        Args:
            score: Performance score (0-100)

        Returns:
            Performance grade
        """
        if score >= 90:
            return "A+ (Excellent)"
        elif score >= 80:
            return "A (Very Good)"
        elif score >= 70:
            return "B (Good)"
        elif score >= 60:
            return "C (Fair)"
        elif score >= 50:
            return "D (Poor)"
        else:
            return "F (Critical)"


# Global instance
db_optimization_service = DatabaseOptimizationService(engine)


async def get_db_optimization_service() -> DatabaseOptimizationService:
    """Get the global database optimization service instance."""
    return db_optimization_service


# Convenience function for query optimization
async def optimized_query(
    query: str,
    params: Optional[dict[str, object]] = None,
) -> tuple[Sequence[Row], QueryMetrics]:
    """Execute query with performance analysis.

    Args:
        query: SQL query
        params: Query parameters

    Returns:
        Tuple of (query result, performance metrics)
    """
    service = await get_db_optimization_service()
    metrics = await service.analyze_query_performance(query, params)

    # Execute query and return results
    async with service.engine.connect() as conn:
        result: CursorResult[Row] = await conn.execute(text(query), params or {})
        data: Sequence[Row] = result.fetchall()

    return data, metrics
