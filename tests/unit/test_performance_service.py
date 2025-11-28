"""Unit tests for PerformanceService."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.services.performance_service import (
    PerformanceOptimizer,
    PerformanceService,
)
from src.infrastructure.cache.redis_service import RedisService


class TestPerformanceService:
    """Test cases for PerformanceService."""

    @pytest.fixture
    def mock_db_engine(self):
        """Create a mock database engine."""
        return AsyncMock(spec=AsyncEngine)

    @pytest.fixture
    def mock_redis_service(self):
        """Create a mock Redis service."""
        redis_service = MagicMock(spec=RedisService)
        redis_service.redis = AsyncMock()
        return redis_service

    @pytest.fixture
    def performance_service(self, mock_db_engine, mock_redis_service):
        """Create PerformanceService instance with mocked dependencies."""
        return PerformanceService(mock_db_engine, mock_redis_service)

    @pytest.mark.asyncio
    async def test_collect_system_metrics_success(self, performance_service):
        """Test successful system metrics collection."""
        with (
            patch("psutil.cpu_percent", return_value=50.0),
            patch("psutil.virtual_memory") as mock_memory,
            patch("psutil.disk_usage") as mock_disk,
            patch("psutil.Process") as mock_process,
        ):
            # Mock memory
            mock_memory.return_value = MagicMock(
                percent=60.0,
                total=8 * 1024**3,  # 8GB
                available=3 * 1024**3,  # 3GB
            )

            # Mock disk
            mock_disk.return_value = MagicMock(
                percent=70.0,
                total=500 * 1024**3,  # 500GB
                free=150 * 1024**3,  # 150GB
            )

            # Mock process
            mock_process_instance = MagicMock()
            mock_process_instance.memory_info.return_value = MagicMock(
                rss=200 * 1024**2
            )  # 200MB
            mock_process_instance.memory_percent.return_value = 5.0
            mock_process_instance.cpu_percent.return_value = 10.0
            mock_process_instance.num_threads.return_value = 8
            mock_process_instance.num_fds.return_value = 50
            mock_process.return_value = mock_process_instance

            metrics = await performance_service.collect_system_metrics()

            assert metrics["cpu_percent"] == 50.0
            assert metrics["memory_percent"] == 60.0
            assert metrics["memory_total_gb"] == 8.0
            assert metrics["memory_available_gb"] == 3.0
            assert metrics["memory_usage_mb"] == 200.0
            assert metrics["memory_percent_process"] == 5.0
            assert metrics["disk_usage_percent"] == 70.0
            assert metrics["process_cpu_percent"] == 10.0
            assert metrics["process_num_threads"] == 8
            assert metrics["process_num_fds"] == 50

    @pytest.mark.asyncio
    async def test_collect_system_metrics_error(self, performance_service):
        """Test system metrics collection with error."""
        with patch("psutil.cpu_percent", side_effect=Exception("System error")):
            metrics = await performance_service.collect_system_metrics()
            assert metrics == {}

    @pytest.mark.asyncio
    async def test_test_database_performance_success(self, performance_service):
        """Test successful database performance testing."""
        # Mock connection and queries
        mock_connection = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [("table1", "col1", "integer")] * 10

        mock_connection.execute.return_value = mock_result
        mock_connection.__aenter__.return_value = mock_connection
        mock_connection.__aexit__.return_value = None

        # Mock transaction
        mock_transaction = AsyncMock()
        mock_transaction.__aenter__.return_value = mock_transaction
        mock_transaction.__aexit__.return_value = None

        performance_service.db_engine.connect.return_value.__aenter__ = (
            mock_connection.__aenter__
        )
        performance_service.db_engine.connect.return_value.__aexit__ = (
            mock_connection.__aexit__
        )
        performance_service.db_engine.begin.return_value.__aenter__ = (
            mock_transaction.__aenter__
        )
        performance_service.db_engine.begin.return_value.__aexit__ = (
            mock_transaction.__aexit__
        )

        # Mock pool
        performance_service.db_engine.pool = MagicMock(
            size=lambda: 10,
            checkedin=lambda: 8,
            checkedout=lambda: 2,
            overflow=lambda: 0,
        )

        metrics = await performance_service.test_database_performance()

        assert metrics["status"] == "healthy"
        assert "connection_time_ms" in metrics
        assert "query_time_ms" in metrics
        assert "transaction_time_ms" in metrics
        assert "rows_returned" in metrics
        assert "pool_stats" in metrics
        assert metrics["rows_returned"] == 10

    @pytest.mark.asyncio
    async def test_test_database_performance_error(self, performance_service):
        """Test database performance testing with error."""
        performance_service.db_engine.connect.side_effect = Exception("Database error")

        metrics = await performance_service.test_database_performance()

        assert metrics["status"] == "error"
        assert "error" in metrics
        assert metrics["connection_time_ms"] == 0
        assert metrics["query_time_ms"] == 0
        assert metrics["transaction_time_ms"] == 0

    @pytest.mark.asyncio
    async def test_test_redis_performance_connected(self, performance_service):
        """Test Redis performance testing when connected."""
        mock_redis = performance_service.redis_service.redis

        # Mock ping
        mock_redis.ping.return_value = True

        # Mock Redis operations
        mock_redis.set = AsyncMock()
        mock_redis.get = AsyncMock(return_value="test_value")
        mock_redis.delete = AsyncMock(return_value=1)

        # Mock Redis info
        mock_redis.info.return_value = {
            "keyspace_hits": 800,
            "keyspace_misses": 200,
            "total_commands_processed": 10000,
            "used_memory": 1024 * 1024,  # 1MB
            "connected_clients": 5,
            "uptime_in_seconds": 3600,
        }

        metrics = await performance_service.test_redis_performance()

        assert metrics["status"] == "healthy"
        assert metrics["connection_time_ms"] > 0
        assert metrics["avg_response_time_ms"] > 0
        assert metrics["hit_rate"] == 0.8  # 800 / (800 + 200)
        assert metrics["total_operations"] == 10000
        assert metrics["memory_usage_bytes"] == 1024 * 1024
        assert metrics["connected_clients"] == 5
        assert metrics["uptime_seconds"] == 3600

    @pytest.mark.asyncio
    async def test_test_redis_performance_not_connected(self, performance_service):
        """Test Redis performance testing when not connected."""
        performance_service.redis_service.redis = None

        metrics = await performance_service.test_redis_performance()

        assert metrics["status"] == "not_connected"
        assert metrics["connection_time_ms"] == 0
        assert metrics["hit_rate"] == 0
        assert metrics["avg_response_time_ms"] == 0

    @pytest.mark.asyncio
    async def test_test_redis_performance_error(self, performance_service):
        """Test Redis performance testing with error."""
        performance_service.redis_service.redis.ping.side_effect = Exception(
            "Redis error"
        )

        metrics = await performance_service.test_redis_performance()

        assert metrics["status"] == "error"
        assert "error" in metrics
        assert metrics["connection_time_ms"] == 0
        assert metrics["avg_response_time_ms"] == 0
        assert metrics["hit_rate"] == 0

    @pytest.mark.asyncio
    async def test_test_application_performance_success(self, performance_service):
        """Test successful application performance testing."""
        # Mock the import and service instantiation to avoid import errors
        with patch("time.time", side_effect=[0, 0.1, 0.1, 0.2]):  # Mock timing
            metrics = await performance_service.test_application_performance()

        assert metrics["status"] == "healthy"
        assert "import_time_ms" in metrics
        assert "instantiation_time_ms" in metrics
        assert metrics["services_loaded"] == 2

    @pytest.mark.asyncio
    async def test_test_application_performance_error(self, performance_service):
        """Test application performance testing with error."""
        with patch("builtins.__import__", side_effect=Exception("Import error")):
            metrics = await performance_service.test_application_performance()

            assert metrics["status"] == "error"
            assert "error" in metrics
            assert metrics["import_time_ms"] == 0
            assert metrics["instantiation_time_ms"] == 0

    def test_record_request(self, performance_service):
        """Test recording a request for performance tracking."""
        response_time_ms = 150.0
        is_error = False

        initial_count = performance_service.total_requests
        initial_errors = performance_service.error_count

        performance_service.record_request(response_time_ms, is_error)

        assert performance_service.total_requests == initial_count + 1
        assert performance_service.error_count == initial_errors
        assert response_time_ms in performance_service.request_times

    def test_record_request_with_error(self, performance_service):
        """Test recording a request that resulted in an error."""
        response_time_ms = 200.0
        is_error = True

        initial_count = performance_service.total_requests
        initial_errors = performance_service.error_count

        performance_service.record_request(response_time_ms, is_error)

        assert performance_service.total_requests == initial_count + 1
        assert performance_service.error_count == initial_errors + 1
        assert response_time_ms in performance_service.request_times

    def test_calculate_performance_summary_empty(self, performance_service):
        """Test calculating performance summary with no requests."""
        performance_service.request_times = []
        performance_service.total_requests = 0
        performance_service.error_count = 0

        summary = performance_service.calculate_performance_summary()

        assert summary["avg_response_time_ms"] == 0
        assert summary["p50_response_time_ms"] == 0
        assert summary["p95_response_time_ms"] == 0
        assert summary["p99_response_time_ms"] == 0
        assert summary["requests_per_second"] == 0
        assert summary["error_rate"] == 0
        assert summary["uptime_seconds"] > 0

    def test_calculate_performance_summary_with_data(self, performance_service):
        """Test calculating performance summary with request data."""
        # Setup test data
        performance_service.request_times = [100.0, 150.0, 200.0, 250.0, 300.0]
        performance_service.total_requests = 5
        performance_service.error_count = 1
        performance_service.start_time = 0  # Set to 0 for predictable uptime

        with patch("time.time", return_value=10):  # Mock 10 seconds uptime
            summary = performance_service.calculate_performance_summary()

            assert summary["avg_response_time_ms"] == 200.0  # (100+150+200+250+300)/5
            assert summary["p50_response_time_ms"] == 200.0  # Median
            assert summary["requests_per_second"] == 0.5  # 5 requests / 10 seconds
            assert summary["error_rate"] == 20.0  # 1 error / 5 requests * 100
            assert summary["uptime_seconds"] == 10

    @pytest.mark.asyncio
    async def test_generate_performance_report(self, performance_service):
        """Test generating comprehensive performance report."""
        # Mock all the sub-methods
        performance_service.collect_system_metrics = AsyncMock(
            return_value={
                "cpu_percent": 50.0,
                "memory_percent": 60.0,
                "disk_usage_percent": 70.0,
            }
        )
        performance_service.test_database_performance = AsyncMock(
            return_value={
                "connection_time_ms": 50.0,
                "status": "healthy",
            }
        )
        performance_service.test_redis_performance = AsyncMock(
            return_value={
                "hit_rate": 0.9,
                "status": "healthy",
            }
        )
        performance_service.test_application_performance = AsyncMock(
            return_value={
                "import_time_ms": 100.0,
                "status": "healthy",
            }
        )
        performance_service.calculate_performance_summary = MagicMock(
            return_value={
                "avg_response_time_ms": 200.0,
                "error_rate": 1.0,
            }
        )

        report = await performance_service.generate_performance_report()

        assert "timestamp" in report
        assert "system_metrics" in report
        assert "database_metrics" in report
        assert "redis_metrics" in report
        assert "application_metrics" in report
        assert "performance_summary" in report
        assert "recommendations" in report
        assert "overall_health" in report
        assert report["overall_health"] == "healthy"  # Low error rate

    @pytest.mark.asyncio
    async def test_generate_performance_report_with_recommendations(
        self, performance_service
    ):
        """Test generating performance report with recommendations."""
        # Mock sub-methods with problematic metrics
        performance_service.collect_system_metrics = AsyncMock(
            return_value={
                "cpu_percent": 90.0,  # High CPU
                "memory_percent": 60.0,
                "disk_usage_percent": 70.0,
            }
        )
        performance_service.test_database_performance = AsyncMock(
            return_value={
                "connection_time_ms": 150.0,  # Slow connection
                "status": "healthy",
            }
        )
        performance_service.test_redis_performance = AsyncMock(
            return_value={
                "hit_rate": 0.7,  # Low hit rate
                "status": "healthy",
            }
        )
        performance_service.test_application_performance = AsyncMock(
            return_value={
                "import_time_ms": 100.0,
                "status": "healthy",
            }
        )
        performance_service.calculate_performance_summary = MagicMock(
            return_value={
                "avg_response_time_ms": 600.0,  # High response time
                "error_rate": 10.0,  # High error rate
            }
        )

        report = await performance_service.generate_performance_report()

        assert len(report["recommendations"]) > 0
        assert any("CPU" in rec for rec in report["recommendations"])
        assert any("database connection" in rec for rec in report["recommendations"])
        assert any("cache" in rec for rec in report["recommendations"])
        assert any("response time" in rec for rec in report["recommendations"])
        assert any("error rate" in rec for rec in report["recommendations"])
        assert report["overall_health"] in ["warning", "critical"]


class TestPerformanceOptimizer:
    """Test cases for PerformanceOptimizer."""

    def test_get_database_optimization_recommendations_healthy(self):
        """Test database recommendations for healthy metrics."""
        db_metrics = {
            "connection_time_ms": 50.0,  # Good
            "query_time_ms": 100.0,  # Good
            "pool_stats": {"overflow": 0},  # Good
        }

        recommendations = (
            PerformanceOptimizer.get_database_optimization_recommendations(db_metrics)
        )

        assert len(recommendations) == 0

    def test_get_database_optimization_recommendations_slow_connection(self):
        """Test database recommendations for slow connection."""
        db_metrics = {
            "connection_time_ms": 150.0,  # Slow
            "query_time_ms": 100.0,
            "pool_stats": {"overflow": 0},
        }

        recommendations = (
            PerformanceOptimizer.get_database_optimization_recommendations(db_metrics)
        )

        assert len(recommendations) >= 2
        assert any("connection pooling" in rec for rec in recommendations)
        assert any("keep-alive" in rec for rec in recommendations)

    def test_get_database_optimization_recommendations_slow_queries(self):
        """Test database recommendations for slow queries."""
        db_metrics = {
            "connection_time_ms": 50.0,
            "query_time_ms": 250.0,  # Slow
            "pool_stats": {"overflow": 0},
        }

        recommendations = (
            PerformanceOptimizer.get_database_optimization_recommendations(db_metrics)
        )

        assert len(recommendations) >= 3
        assert any("indexes" in rec for rec in recommendations)
        assert any("EXPLAIN ANALYZE" in rec for rec in recommendations)
        assert any("caching" in rec for rec in recommendations)

    def test_get_database_optimization_recommendations_pool_overflow(self):
        """Test database recommendations for pool overflow."""
        db_metrics = {
            "connection_time_ms": 50.0,
            "query_time_ms": 100.0,
            "pool_stats": {"overflow": 10},  # High overflow
        }

        recommendations = (
            PerformanceOptimizer.get_database_optimization_recommendations(db_metrics)
        )

        assert len(recommendations) >= 1
        assert any("pool size" in rec for rec in recommendations)

    def test_get_redis_optimization_recommendations_healthy(self):
        """Test Redis recommendations for healthy metrics."""
        redis_metrics = {
            "hit_rate": 0.9,  # Good
            "avg_response_time_ms": 5.0,  # Good
            "memory_usage_bytes": 512 * 1024 * 1024,  # 512MB, good
        }

        recommendations = PerformanceOptimizer.get_redis_optimization_recommendations(
            redis_metrics
        )

        assert len(recommendations) == 0

    def test_get_redis_optimization_recommendations_low_hit_rate(self):
        """Test Redis recommendations for low hit rate."""
        redis_metrics = {
            "hit_rate": 0.6,  # Low
            "avg_response_time_ms": 5.0,
            "memory_usage_bytes": 512 * 1024 * 1024,
        }

        recommendations = PerformanceOptimizer.get_redis_optimization_recommendations(
            redis_metrics
        )

        assert len(recommendations) >= 3
        assert any("TTL" in rec for rec in recommendations)
        assert any("warming" in rec for rec in recommendations)
        assert any("key patterns" in rec for rec in recommendations)

    def test_get_redis_optimization_recommendations_slow_response(self):
        """Test Redis recommendations for slow response."""
        redis_metrics = {
            "hit_rate": 0.9,
            "avg_response_time_ms": 15.0,  # Slow
            "memory_usage_bytes": 512 * 1024 * 1024,
        }

        recommendations = PerformanceOptimizer.get_redis_optimization_recommendations(
            redis_metrics
        )

        assert len(recommendations) >= 2
        assert any("memory optimization" in rec for rec in recommendations)
        assert any("configuration" in rec for rec in recommendations)

    def test_get_redis_optimization_recommendations_high_memory(self):
        """Test Redis recommendations for high memory usage."""
        redis_metrics = {
            "hit_rate": 0.9,
            "avg_response_time_ms": 5.0,
            "memory_usage_bytes": 2 * 1024 * 1024 * 1024,  # 2GB, high
        }

        recommendations = PerformanceOptimizer.get_redis_optimization_recommendations(
            redis_metrics
        )

        assert len(recommendations) >= 2
        assert any("eviction" in rec for rec in recommendations)
        assert any("clustering" in rec for rec in recommendations)

    def test_get_system_optimization_recommendations_healthy(self):
        """Test system recommendations for healthy metrics."""
        system_metrics = {
            "cpu_percent": 50.0,  # Good
            "memory_percent": 60.0,  # Good
            "disk_usage_percent": 70.0,  # Good
        }

        recommendations = PerformanceOptimizer.get_system_optimization_recommendations(
            system_metrics
        )

        assert len(recommendations) == 0

    def test_get_system_optimization_recommendations_high_cpu(self):
        """Test system recommendations for high CPU."""
        system_metrics = {
            "cpu_percent": 90.0,  # High
            "memory_percent": 60.0,
            "disk_usage_percent": 70.0,
        }

        recommendations = PerformanceOptimizer.get_system_optimization_recommendations(
            system_metrics
        )

        assert len(recommendations) >= 3
        assert any("load balancing" in rec for rec in recommendations)
        assert any("CPU-intensive" in rec for rec in recommendations)
        assert any("priority" in rec for rec in recommendations)

    def test_get_system_optimization_recommendations_high_memory(self):
        """Test system recommendations for high memory."""
        system_metrics = {
            "cpu_percent": 50.0,
            "memory_percent": 90.0,  # High
            "disk_usage_percent": 70.0,
        }

        recommendations = PerformanceOptimizer.get_system_optimization_recommendations(
            system_metrics
        )

        assert len(recommendations) >= 3
        assert any("memory leak" in rec for rec in recommendations)
        assert any("usage patterns" in rec for rec in recommendations)
        assert any("swap space" in rec for rec in recommendations)

    def test_get_system_optimization_recommendations_high_disk(self):
        """Test system recommendations for high disk usage."""
        system_metrics = {
            "cpu_percent": 50.0,
            "memory_percent": 60.0,
            "disk_usage_percent": 95.0,  # High
        }

        recommendations = PerformanceOptimizer.get_system_optimization_recommendations(
            system_metrics
        )

        assert len(recommendations) >= 2
        assert any("rotation" in rec for rec in recommendations)
        assert any("cleanup" in rec for rec in recommendations)
