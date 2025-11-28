"""
Async operation optimization service with batch processing and parallel execution strategies.


This service provides comprehensive async operation optimization including:
- Parallel execution management
- Batch processing optimization
- Memory-efficient streaming
- Resource pooling
- Async context management
- Performance monitoring for async operations"""

import asyncio
import gc
import os
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from types import TracebackType
from typing import (
    Any,
    Optional,
    TypedDict,
    TypeVar,
    Union,
    cast,
)

import psutil

from src.core.types.shared_types import JSONValue

# For Python 3.9 compatibility
try:
    from typing_extensions import ParamSpec
except ImportError:
    raise ImportError(
        "typing_extensions is required for this Python version. "
        "Please install it with: pip install typing_extensions"
    )


T = TypeVar("T")
P = ParamSpec("P")


# TypedDict for structured JSON data
class PerformanceMetrics(TypedDict, total=False):
    """Performance metrics data structure."""

    execution_time_seconds: float
    throughput_per_second: float
    status: str
    error: str


class ConcurrencyTestResults(TypedDict):
    """Concurrency test results data structure."""

    optimal_concurrency: int
    concurrency_test_results: dict[int, PerformanceMetrics]
    recommendation: str


class OperationMetrics(TypedDict, total=False):
    """Operation metrics data structure."""

    operation_name: str
    total_executions: int
    total_items_processed: int
    average_execution_time_ms: float
    average_throughput_items_per_second: float
    error_rate_percent: float
    total_errors: int
    metrics_history: list[dict[str, Any]]


class BatchSize(Enum):
    """Batch size strategies."""

    SMALL = 5
    MEDIUM = 20
    LARGE = 50
    ADAPTIVE = "adaptive"


class ParallelStrategy(Enum):
    """Parallel execution strategies."""

    ASYNCIO_GATHER = "asyncio_gather"
    SEMAPHORE_LIMITED = "semaphore_limited"
    THREAD_POOL = "thread_pool"
    ADAPTIVE = "adaptive"


@dataclass
class BatchConfig:
    """Configuration for batch processing."""

    batch_size: Union[int, BatchSize]
    max_concurrency: int = 10
    timeout_seconds: float = 30.0
    retry_attempts: int = 3
    retry_delay: float = 1.0
    memory_limit_mb: Optional[int] = None
    adaptive_threshold: float = 0.8  # Memory usage threshold for adaptive sizing


@dataclass
class AsyncOperationMetrics:
    """Metrics for async operations."""

    operation_name: str
    total_items: int
    execution_time_ms: float
    concurrency_level: int
    memory_peak_mb: float
    success_count: int
    error_count: int
    throughput_items_per_second: float


class MemoryEfficientStream:
    """Memory-efficient streaming for large datasets."""

    def __init__(
        self, chunk_size: int = 1000, memory_limit_mb: Optional[int] = None
    ) -> None:
        """Initialize memory-efficient stream.

        Args:
            chunk_size: Number of items to process in each chunk
            memory_limit_mb: Optional memory limit in MB
        """
        self.chunk_size = chunk_size
        self.memory_limit_mb = memory_limit_mb
        self.processed_count = 0
        self.start_time = time.time()

    async def stream_process(
        self,
        data_source: AsyncIterator[T],
        processor: Callable[[list[T]], Union[list[T], JSONValue]],
    ) -> AsyncIterator[Union[list[T], JSONValue]]:
        """Process data stream in memory-efficient chunks.

        Args:
            data_source: Async iterator of data to process
            processor: Function to process each chunk

        Yields:
            Processed results
        """
        chunk = []
        memory_check_counter = 0

        async for item in data_source:
            chunk.append(item)
            memory_check_counter += 1

            # Process chunk when full or memory limit reached
            if (
                len(chunk) >= self.chunk_size
                or (
                    self.memory_limit_mb is not None
                    and memory_check_counter % 100 == 0
                    and self._check_memory_usage() > self.memory_limit_mb
                )
            ) and chunk:
                result = await self._process_chunk_with_monitoring(chunk, processor)
                yield result
                self.processed_count += len(chunk)
                chunk = []

                # Trigger garbage collection for memory efficiency
                if (
                    self.chunk_size > 0
                    and self.processed_count % (self.chunk_size * 10) == 0
                ):
                    gc.collect()

        # Process remaining items
        if chunk:
            result = await self._process_chunk_with_monitoring(chunk, processor)
            yield result
            self.processed_count += len(chunk)

    def _check_memory_usage(self) -> float:
        """Check current memory usage in MB.

        Returns:
            Memory usage in MB
        """
        try:
            process = psutil.Process()
            return cast("float", process.memory_info().rss / (1024 * 1024))
        except ImportError:
            # Fallback if psutil is not available
            return 0.0

    async def _process_chunk_with_monitoring(
        self, chunk: list[T], processor: Callable[[list[T]], Union[list[T], JSONValue]]
    ) -> Union[list[T], JSONValue]:
        """Process chunk with memory monitoring.

        Args:
            chunk: Data chunk to process
            processor: Processing function

        Returns:
            Processed result
        """
        # Monitor memory before processing
        memory_before = self._check_memory_usage()

        try:
            # Check if processor is async or sync
            if asyncio.iscoroutinefunction(processor):
                return cast("Union[list[T], JSONValue]", await processor(chunk))
            else:
                # Run sync processor in thread pool
                loop = asyncio.get_event_loop()
                return cast(
                    "Union[list[T], JSONValue]",
                    await loop.run_in_executor(None, processor, chunk),
                )
        finally:
            # Monitor memory after processing
            memory_after = self._check_memory_usage()
            memory_delta = memory_after - memory_before

            # If memory grew significantly, trigger garbage collection
            if memory_delta > 10:  # 10MB increase
                gc.collect()


class AsyncOptimizationService:
    """Service for optimizing async operations."""

    def __init__(self) -> None:
        """Initialize async optimization service."""
        self.operation_metrics: list[AsyncOperationMetrics] = []
        self.concurrent_limiters: dict[str, asyncio.Semaphore] = {}
        self.thread_pools: dict[str, ThreadPoolExecutor] = {}
        self.adaptive_configs: dict[str, BatchConfig] = {}

    async def execute_parallel(
        self,
        operations: list[Callable[..., T]],
        strategy: ParallelStrategy = ParallelStrategy.ASYNCIO_GATHER,
        max_concurrency: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> list[T]:
        """Execute operations in parallel with optimal strategy.

        Args:
            operations: List of async operations to execute
            strategy: Parallel execution strategy
            max_concurrency: Maximum concurrent operations
            timeout: Timeout for each operation

        Returns:
            List of results
        """
        start_time = time.time()
        operation_count = len(operations)

        if not operations:
            return []

        # Determine optimal concurrency (use os.cpu_count as fallback)
        try:
            cpu_count = os.cpu_count() or 1
        except (ImportError, AttributeError):
            cpu_count = 1

        concurrency = max_concurrency or min(operation_count, cpu_count * 2)

        results: list[T] = []
        if strategy == ParallelStrategy.ASYNCIO_GATHER:
            results = await self._execute_with_gather(operations, timeout)
        elif strategy == ParallelStrategy.SEMAPHORE_LIMITED:
            results = await self._execute_with_semaphore(
                operations, concurrency, timeout
            )
        elif strategy == ParallelStrategy.THREAD_POOL:
            results = await self._execute_with_thread_pool(
                operations, concurrency, timeout
            )
        else:  # ADAPTIVE
            results = await self._execute_adaptive(operations, timeout)

        execution_time = (time.time() - start_time) * 1000

        # Record metrics
        metrics = AsyncOperationMetrics(
            operation_name="parallel_execution",
            total_items=operation_count,
            execution_time_ms=execution_time,
            concurrency_level=concurrency,
            memory_peak_mb=0,  # Could be implemented if needed
            success_count=len(results),
            error_count=operation_count - len(results),
            throughput_items_per_second=operation_count / (execution_time / 1000)
            if execution_time > 0
            else 0,
        )
        self.operation_metrics.append(metrics)

        return results

    async def _execute_with_gather(
        self, operations: list[Callable[..., T]], timeout: Optional[float]
    ) -> list[T]:
        """Execute operations using asyncio.gather.

        Args:
            operations: Operations to execute
            timeout: Timeout for operations

        Returns:
            List of results
        """
        # Create awaitable tasks from operations
        awaitables: list[asyncio.Future[T]] = []
        for op in operations:
            if asyncio.iscoroutinefunction(op):
                awaitables.append(asyncio.create_task(op()))
            else:
                # Wrap sync functions to run in thread pool
                loop = asyncio.get_event_loop()
                awaitables.append(asyncio.create_task(loop.run_in_executor(None, op)))

        if timeout:
            results = await asyncio.gather(
                *awaitables, return_exceptions=True, timeout=timeout
            )
        else:
            results = await asyncio.gather(*awaitables, return_exceptions=True)

        # Filter out exceptions and cast to T
        return [
            cast("T", result) for result in results if not isinstance(result, Exception)
        ]

    async def _execute_with_semaphore(
        self,
        operations: list[Callable[..., T]],
        max_concurrency: int,
        timeout: Optional[float],
    ) -> list[T]:
        """Execute operations with semaphore limiting concurrency.

        Args:
            operations: Operations to execute
            max_concurrency: Maximum concurrent operations
            timeout: Timeout for operations

        Returns:
            List of results
        """
        semaphore = asyncio.Semaphore(max_concurrency)

        async def limited_operation(op: Callable[..., T]) -> T:
            async with semaphore:
                if asyncio.iscoroutinefunction(op):
                    if timeout:
                        return cast("T", await asyncio.wait_for(op(), timeout=timeout))
                    else:
                        return cast("T", await op())
                else:
                    # Run sync function in thread pool
                    loop = asyncio.get_event_loop()
                    if timeout:
                        return cast(
                            "T",
                            await asyncio.wait_for(
                                loop.run_in_executor(None, op), timeout=timeout
                            ),
                        )
                    else:
                        return cast("T", await loop.run_in_executor(None, op))

        results = await asyncio.gather(
            *[limited_operation(op) for op in operations], return_exceptions=True
        )

        # Filter out exceptions
        return [
            cast("T", result) for result in results if not isinstance(result, Exception)
        ]

    async def _execute_with_thread_pool(
        self,
        operations: list[Callable[..., T]],
        max_workers: int,
        timeout: Optional[float],
    ) -> list[T]:
        """Execute operations using thread pool for CPU-bound tasks.

        Args:
            operations: Operations to execute
            max_workers: Maximum thread pool workers
            timeout: Timeout for operations

        Returns:
            List of results
        """
        loop = asyncio.get_event_loop()

        # Create thread pool if not exists
        pool_name = f"default_pool_{max_workers}"
        if pool_name not in self.thread_pools:
            self.thread_pools[pool_name] = ThreadPoolExecutor(max_workers=max_workers)

        thread_pool = self.thread_pools[pool_name]

        async def run_in_thread(op: Callable[..., T]) -> T:
            # For async functions, just await them
            if asyncio.iscoroutinefunction(op):
                if timeout:
                    return cast("T", await asyncio.wait_for(op(), timeout=timeout))
                else:
                    return cast("T", await op())
            else:
                # For sync functions, run in thread pool
                if timeout:
                    return cast(
                        "T",
                        await asyncio.wait_for(
                            loop.run_in_executor(thread_pool, op), timeout=timeout
                        ),
                    )
                else:
                    return cast("T", await loop.run_in_executor(thread_pool, op))

        results = await asyncio.gather(
            *[run_in_thread(op) for op in operations], return_exceptions=True
        )

        # Filter out exceptions
        return [
            cast("T", result) for result in results if not isinstance(result, Exception)
        ]

    async def _execute_adaptive(
        self, operations: list[Callable[..., T]], timeout: Optional[float]
    ) -> list[T]:
        """Execute operations with adaptive strategy selection.

        Args:
            operations: Operations to execute
            timeout: Timeout for operations

        Returns:
            List of results
        """
        operation_count = len(operations)

        # Choose strategy based on operation count
        if operation_count <= 5:
            return await self._execute_with_gather(operations, timeout)
        elif operation_count <= 20:
            return await self._execute_with_semaphore(
                operations, min(10, operation_count), timeout
            )
        else:
            return await self._execute_with_thread_pool(
                operations, min(20, operation_count), timeout
            )

    async def batch_process(
        self,
        data_items: list[T],
        processor: Callable[[list[T]], list[Union[T, JSONValue]]],
        config: BatchConfig,
    ) -> list[Union[T, JSONValue]]:
        """Process items in optimized batches.

        Args:
            data_items: Items to process
            processor: Batch processing function
            config: Batch processing configuration

        Returns:
            List of processed results
        """
        start_time = time.time()
        total_items = len(data_items)

        if not data_items:
            return []

        # Determine optimal batch size
        batch_size = self._determine_optimal_batch_size(config, total_items)

        # Create batches
        batches = [
            data_items[i : i + batch_size] for i in range(0, total_items, batch_size)
        ]

        # Process batches with concurrency control
        results: list[Union[T, JSONValue]] = []
        semaphore = asyncio.Semaphore(config.max_concurrency)

        async def process_batch_with_limit(batch: list[T]) -> list[Union[T, JSONValue]]:
            async with semaphore:
                try:
                    # The types are compatible - this is a known mypy limitation
                    # with nested functions
                    return await self._process_batch_with_retry(
                        batch, processor, config
                    )
                except Exception as e:
                    print(f"Batch processing error: {e}")
                    return []

        # Execute all batches
        batch_results = await self.execute_parallel(
            [lambda b=b: process_batch_with_limit(b) for b in batches],
            strategy=ParallelStrategy.SEMAPHORE_LIMITED,
            max_concurrency=config.max_concurrency,
        )

        # Flatten results
        for batch_result in batch_results:
            if isinstance(batch_result, list):
                results.extend(batch_result)

        execution_time = (time.time() - start_time) * 1000

        # Record metrics
        metrics = AsyncOperationMetrics(
            operation_name="batch_process",
            total_items=total_items,
            execution_time_ms=execution_time,
            concurrency_level=config.max_concurrency,
            memory_peak_mb=0,  # Could be implemented
            success_count=len(results),
            error_count=total_items - len(results),
            throughput_items_per_second=total_items / (execution_time / 1000)
            if execution_time > 0
            else 0,
        )
        self.operation_metrics.append(metrics)

        return results

    def _determine_optimal_batch_size(
        self, config: BatchConfig, total_items: int
    ) -> int:
        """Determine optimal batch size based on configuration.

        Args:
            config: Batch configuration
            total_items: Total number of items

        Returns:
            Optimal batch size
        """
        if isinstance(config.batch_size, int):
            return min(config.batch_size, total_items)
        elif config.batch_size == BatchSize.ADAPTIVE:
            # Adaptive sizing based on item count and memory
            if total_items < 100:
                return BatchSize.SMALL.value
            elif total_items < 1000:
                return BatchSize.MEDIUM.value
            else:
                return BatchSize.LARGE.value
        else:
            return cast("int", config.batch_size.value)

    async def _process_batch_with_retry(
        self,
        batch: list[T],
        processor: Callable[[list[T]], list[Union[T, JSONValue]]],
        config: BatchConfig,
    ) -> list[Union[T, JSONValue]]:
        """Process batch with retry logic.

        Args:
            batch: Batch to process
            processor: Processing function
            config: Batch configuration

        Returns:
            Processed results
        """
        last_exception = None

        for attempt in range(config.retry_attempts + 1):
            # PERF203: try-except within loop is acceptable for retry logic
            # ruff: noqa: PERF203
            try:
                if asyncio.iscoroutinefunction(processor):
                    result = await processor(batch)
                    return cast("list[Union[T, JSONValue]]", result)
                else:
                    loop = asyncio.get_event_loop()
                    result = await loop.run_in_executor(None, processor, batch)
                    return cast("list[Union[T, JSONValue]]", result)

            except Exception as e:
                last_exception = e
                if attempt < config.retry_attempts:
                    await asyncio.sleep(
                        config.retry_delay * (2**attempt)
                    )  # Exponential backoff
                else:
                    raise last_exception

        return []

    async def create_memory_efficient_stream(
        self,
        _data_source: AsyncIterator[T],
        chunk_size: int = 1000,
        memory_limit_mb: Optional[int] = None,
    ) -> MemoryEfficientStream:
        """Create memory-efficient stream for processing large datasets.

        Args:
            data_source: Async data source
            chunk_size: Chunk size for processing
            memory_limit_mb: Memory limit in MB

        Returns:
            Memory efficient stream
        """
        return MemoryEfficientStream(chunk_size, memory_limit_mb)

    async def monitor_async_performance(self, operation_name: str) -> OperationMetrics:
        """Get performance metrics for async operations.

        Args:
            operation_name: Name of operation to analyze

        Returns:
            Performance metrics
        """
        operation_metrics = [
            m for m in self.operation_metrics if m.operation_name == operation_name
        ]

        if not operation_metrics:
            return cast("OperationMetrics", {"error": "No metrics found for operation"})

        # Calculate statistics
        total_items = sum(m.total_items for m in operation_metrics)
        avg_execution_time = sum(m.execution_time_ms for m in operation_metrics) / len(
            operation_metrics
        )
        avg_throughput = sum(
            m.throughput_items_per_second for m in operation_metrics
        ) / len(operation_metrics)
        total_errors = sum(m.error_count for m in operation_metrics)
        error_rate = (total_errors / total_items * 100) if total_items > 0 else 0

        return cast(
            "OperationMetrics",
            {
                "operation_name": operation_name,
                "total_executions": len(operation_metrics),
                "total_items_processed": total_items,
                "average_execution_time_ms": round(avg_execution_time, 2),
                "average_throughput_items_per_second": round(avg_throughput, 2),
                "error_rate_percent": round(error_rate, 2),
                "total_errors": total_errors,
                "metrics_history": [
                    {
                        "timestamp": m.execution_time_ms,
                        "items": m.total_items,
                        "throughput": m.throughput_items_per_second,
                        "concurrency": m.concurrency_level,
                    }
                    for m in operation_metrics[-10:]  # Last 10 executions
                ],
            },
        )

    async def optimize_concurrency_for_workload(
        self,
        test_operation: Callable[..., T],
        test_data: list[T],
        max_concurrency: int = 50,
    ) -> ConcurrencyTestResults:
        """Find optimal concurrency level for specific workload.

        Args:
            test_operation: Operation to test
            test_data: Test data for operation
            max_concurrency: Maximum concurrency to test

        Returns:
            Optimal concurrency analysis
        """
        results: dict[int, PerformanceMetrics] = {}

        # Test different concurrency levels
        concurrency_levels = (
            [1, 2, 5, 10, 20, 30, 50]
            if max_concurrency >= 50
            else list(range(1, max_concurrency + 1, max(max_concurrency // 10, 1)))
        )

        for concurrency in concurrency_levels:
            operations = [lambda d=item: test_operation(d) for item in test_data]

            start_time = time.time()
            try:
                test_subset = operations[: min(10, len(operations))]
                await self.execute_parallel(
                    test_subset,  # Test with subset for speed
                    strategy=ParallelStrategy.SEMAPHORE_LIMITED,
                    max_concurrency=concurrency,
                )
                execution_time = time.time() - start_time
                throughput = len(test_data) / execution_time

                results[concurrency] = cast(
                    "PerformanceMetrics",
                    {
                        "execution_time_seconds": execution_time,
                        "throughput_per_second": throughput,
                        "status": "success",
                    },
                )

            except Exception as e:
                results[concurrency] = cast(
                    "PerformanceMetrics",
                    {
                        "execution_time_seconds": float("inf"),
                        "throughput_per_second": 0,
                        "status": f"error: {e!s}",
                    },
                )

            # Small delay between tests
            await asyncio.sleep(0.1)

        # Find optimal concurrency
        successful_results = {
            k: v for k, v in results.items() if v.get("status") == "success"
        }
        if successful_results:
            optimal_concurrency = max(
                successful_results.keys(),
                key=lambda k: cast(
                    "float", successful_results[k].get("throughput_per_second", 0)
                ),
            )
        else:
            optimal_concurrency = 1

        return cast(
            "ConcurrencyTestResults",
            {
                "optimal_concurrency": optimal_concurrency,
                "concurrency_test_results": results,
                "recommendation": (
                    f"Use {optimal_concurrency} concurrent operations for optimal throughput"
                ),
            },
        )

    async def cleanup_resources(self) -> None:
        """Clean up thread pools and other resources."""
        for pool_name, pool in self.thread_pools.items():
            pool.shutdown(wait=True)
            del self.thread_pools[pool_name]

        self.concurrent_limiters.clear()
        self.adaptive_configs.clear()


# Global service instance
async_optimization_service = AsyncOptimizationService()


async def get_async_optimization_service() -> AsyncOptimizationService:
    """Get the global async optimization service instance."""
    return async_optimization_service


# Convenience functions for common async optimization patterns
async def parallel_map(
    processor: Callable[[T], T],
    items: list[T],
    max_concurrency: Optional[int] = None,
) -> list[T]:
    """Apply processor to items in parallel.

    Args:
        processor: Function to apply to each item
        items: Items to process
        max_concurrency: Maximum concurrent operations

    Returns:
        List of processed items
    """
    if processor is None or not items:
        return []

    service = await get_async_optimization_service()
    operations = [lambda item=item: processor(item) for item in items]

    results = await service.execute_parallel(
        operations,
        strategy=ParallelStrategy.ASYNCIO_GATHER
        if not max_concurrency
        else ParallelStrategy.SEMAPHORE_LIMITED,
        max_concurrency=max_concurrency,
    )

    # Filter out exceptions
    return [result for result in results if not isinstance(result, Exception)]


async def stream_process_large_dataset(
    data_source: AsyncIterator[T],
    processor: Callable[[list[T]], Union[list[T]]],
    chunk_size: int = 1000,
) -> AsyncIterator[Union[list[T], JSONValue]]:
    """Process large dataset efficiently using streaming.

    Args:
        data_source: Async data source
        processor: Batch processor function
        chunk_size: Processing chunk size

    Yields:
        Processed results
    """
    service = await get_async_optimization_service()
    stream = await service.create_memory_efficient_stream(data_source, chunk_size)

    async for result in stream.stream_process(data_source, processor):
        yield result


# Context manager for async operation monitoring
class AsyncOperationMonitor:
    """Context manager for monitoring async operations."""

    def __init__(self, operation_name: str) -> None:
        """Initialize monitor.

        Args:
            operation_name: Name of operation being monitored
        """
        self.operation_name = operation_name
        self.start_time: Optional[float] = None
        self.service: Optional[AsyncOptimizationService] = None

    async def __aenter__(self) -> "AsyncOperationMonitor":
        """Enter monitoring context."""
        self.start_time = time.time()
        self.service = await get_async_optimization_service()
        return self

    async def __aexit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> Optional[bool]:
        """Exit monitoring context."""
        if self.start_time is not None and self.service is not None:
            execution_time = (time.time() - self.start_time) * 1000

            # Record basic metrics
            metrics = AsyncOperationMetrics(
                operation_name=self.operation_name,
                total_items=1,
                execution_time_ms=execution_time,
                concurrency_level=1,
                memory_peak_mb=0,
                success_count=0 if exc_type else 1,
                error_count=1 if exc_type else 0,
                throughput_items_per_second=1 / (execution_time / 1000)
                if execution_time > 0
                else 0,
            )
            self.service.operation_metrics.append(metrics)

        return False  # Don't suppress exceptions
