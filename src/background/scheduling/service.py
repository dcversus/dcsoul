"""
Smart Scheduling Service
PRP-014: Smart Notification and Alert System

Intelligent scheduling system for background tasks with user preferences,
load balancing, and optimal timing algorithms.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional, TypedDict, Union, cast

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.triggers.interval import IntervalTrigger
except ImportError:
    # Fallback types when apscheduler is not available
    AsyncIOScheduler = None
    CronTrigger = None
    DateTrigger = None
    IntervalTrigger = None

from src.core.types.base_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

logger = logging.getLogger(__name__)


class QuietHoursPreferences(TypedDict):
    """Quiet hours preference structure."""

    start: int
    end: int


class UserPreferences(TypedDict, total=False):
    """User preferences structure."""

    quiet_hours: QuietHoursPreferences
    preferred_hours: list[int]


class TaskHistoryEntry(TypedDict):
    """Task history entry structure."""

    task_id: str
    task_name: str
    status: str
    execution_time: Optional[str]
    run_count: int
    failure_count: int


class TaskStatus(Enum):
    """Task execution status."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class TaskPriority(Enum):
    """Task priority levels."""

    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


class ScheduleType(Enum):
    """Types of scheduling patterns."""

    IMMEDIATE = "immediate"
    DELAYED = "delayed"
    RECURRING = "recurring"
    CRON = "cron"


@dataclass
class TaskDefinition:
    """Definition of a scheduled task."""

    id: str
    name: str
    func: Callable[..., Any]
    args: tuple[Any, ...] = field(default_factory=tuple)
    kwargs: dict[str, JSONValue] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    max_retries: int = 3
    retry_delay: int = 60  # seconds
    timeout: Optional[int] = None  # seconds
    tags: list[str] = field(default_factory=list)


@dataclass
class ScheduledTask:
    """A scheduled task instance."""

    task_def: TaskDefinition
    schedule_type: ScheduleType
    trigger: Any  # Will be DateTrigger, IntervalTrigger, CronTrigger or None
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now())
    scheduled_at: Optional[datetime] = None
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    run_count: int = 0
    failure_count: int = 0
    last_error: Optional[str] = None
    is_active: bool = True


class LoadBalancer:
    """Load balancer for task execution across system resources."""

    def __init__(self, max_concurrent_tasks: int = 10) -> None:
        self.max_concurrent_tasks = max_concurrent_tasks
        self.current_load = 0
        self.task_queue: asyncio.Queue[ScheduledTask] = asyncio.Queue()
        self.running_tasks: set[str] = set()

    async def submit_task(self, task: ScheduledTask) -> bool:
        """Submit task to load balancer."""
        if self.current_load < self.max_concurrent_tasks:
            return await self._execute_task(task)
        else:
            await self.task_queue.put(task)
            return True

    async def _execute_task(self, task: ScheduledTask) -> bool:
        """Execute a task."""
        self.current_load += 1
        self.running_tasks.add(task.task_def.id)

        try:
            task.status = TaskStatus.RUNNING
            task.last_run = datetime.utcnow()

            # Execute with timeout if specified
            if task.task_def.timeout:
                await asyncio.wait_for(
                    task.task_def.func(*task.task_def.args, **task.task_def.kwargs),
                    timeout=task.task_def.timeout,
                )
            else:
                await task.task_def.func(*task.task_def.args, **task.task_def.kwargs)

            task.status = TaskStatus.COMPLETED
            task.run_count += 1
            logger.info(f"Task {task.task_def.id} completed successfully")

            return True

        except TimeoutError:
            task.status = TaskStatus.FAILED
            task.last_error = "Task timeout"
            task.failure_count += 1
            logger.error(f"Task {task.task_def.id} timed out")
            return False

        except Exception as e:
            task.status = TaskStatus.FAILED
            task.last_error = str(e)
            task.failure_count += 1
            logger.error(f"Task {task.task_def.id} failed: {e}")
            return False

        finally:
            self.current_load -= 1
            self.running_tasks.discard(task.task_def.id)

            # Process next task in queue
            if not self.task_queue.empty():
                next_task = await self.task_queue.get()
                task_ref = asyncio.create_task(self._execute_task(next_task))
                # Store reference to prevent task from being garbage collected
                setattr(self, f"_task_ref_{id(next_task)}", task_ref)

    def get_load_status(self) -> dict[str, JSONValue]:
        """Get current load balancer status."""
        return {
            "current_load": self.current_load,
            "max_concurrent_tasks": self.max_concurrent_tasks,
            "running_tasks": list(self.running_tasks),
            "queued_tasks": self.task_queue.qsize(),
        }


class SmartSchedulingService:
    """
    Intelligent scheduling service for background tasks.

    Features:
    - Multiple scheduling patterns (immediate, delayed, recurring, cron)
    - Priority-based task execution
    - Load balancing and resource management
    - Automatic retry with exponential backoff
    - User preference-based scheduling
    - Performance monitoring and analytics
    """

    def __init__(self, redis_service: RedisService, max_concurrent_tasks: int = 10):
        """Initialize smart scheduling service."""
        self.redis = redis_service
        self.load_balancer = LoadBalancer(max_concurrent_tasks)
        self.scheduler = AsyncIOScheduler()

        # Task storage
        self.tasks: dict[str, ScheduledTask] = {}
        self.task_history: list[TaskHistoryEntry] = []

        # Configuration
        self.default_timezone = timezone.utc
        self.max_history_size = 1000
        self.cleanup_interval = timedelta(hours=1)

        # Performance metrics
        self.metrics = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "average_execution_time": 0.0,
        }

    def start(self) -> None:
        """Start the scheduling service."""
        try:
            self.scheduler.start()

            # Schedule periodic cleanup
            self.scheduler.add_job(
                self._cleanup_old_tasks,
                "interval",
                hours=1,
                id="cleanup_old_tasks",
                max_instances=1,
            )

            # Schedule metrics update
            self.scheduler.add_job(
                self._update_metrics,
                "interval",
                minutes=5,
                id="update_metrics",
                max_instances=1,
            )

            logger.info("Smart scheduling service started successfully")

        except Exception as e:
            logger.error(f"Failed to start scheduling service: {e}")
            raise

    def stop(self) -> None:
        """Stop the scheduling service."""
        try:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=True)
            logger.info("Smart scheduling service stopped")

        except Exception as e:
            logger.error(f"Error stopping scheduling service: {e}")

    async def schedule_task(
        self,
        task_def: TaskDefinition,
        schedule_type: ScheduleType = ScheduleType.IMMEDIATE,
        schedule_params: Union[dict, None] = None,
        user_preferences: Union[dict, None] = None,
    ) -> str:
        """
        Schedule a new task.

        Args:
            task_def: Task definition
            schedule_type: Type of scheduling
            schedule_params: Scheduling parameters
            user_preferences: User-specific preferences

        Returns:
            Task ID
        """
        try:
            # Generate unique task ID if not provided
            if not task_def.id:
                task_def.id = f"task_{datetime.utcnow().timestamp()}"

            # Apply user preferences if provided
            if user_preferences:
                schedule_params = self._apply_user_preferences(
                    schedule_params, user_preferences
                )

            # Create trigger based on schedule type
            trigger = self._create_trigger(schedule_type, schedule_params)

            # Create scheduled task
            scheduled_task = ScheduledTask(
                task_def=task_def,
                schedule_type=schedule_type,
                trigger=trigger,
            )

            # Set next run time
            if hasattr(trigger, "get_next_fire_time"):
                scheduled_task.next_run = trigger.get_next_fire_time(
                    None, self.default_timezone
                )

            # Store task
            self.tasks[task_def.id] = scheduled_task
            self.metrics["total_tasks"] += 1

            # Add to scheduler
            self.scheduler.add_job(
                self._execute_scheduled_task,
                trigger=trigger,
                args=[scheduled_task],
                id=task_def.id,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=300,  # 5 minutes
            )

            # Store in Redis for persistence
            await self._store_task(scheduled_task)

            logger.info(f"Task {task_def.id} scheduled successfully")
            return task_def.id

        except Exception as e:
            logger.error(f"Failed to schedule task: {e}")
            raise

    def _create_trigger(
        self, schedule_type: ScheduleType, params: Optional[dict[str, Any]]
    ) -> Any:  # Will be DateTrigger, IntervalTrigger, or CronTrigger
        """Create scheduler trigger based on type and parameters."""
        params = params or {}

        if schedule_type == ScheduleType.IMMEDIATE:
            return DateTrigger(
                run_date=datetime.now(self.default_timezone) + timedelta(seconds=1)
            )

        elif schedule_type == ScheduleType.DELAYED:
            delay = params.get("delay", 0)  # seconds
            run_date = datetime.now(self.default_timezone) + timedelta(seconds=delay)
            return DateTrigger(run_date=run_date)

        elif schedule_type == ScheduleType.RECURRING:
            interval = params.get("interval", 3600)  # seconds (default 1 hour)
            return IntervalTrigger(seconds=interval)

        elif schedule_type == ScheduleType.CRON:
            return CronTrigger(
                minute=params.get("minute", "*"),
                hour=params.get("hour", "*"),
                day=params.get("day", "*"),
                month=params.get("month", "*"),
                day_of_week=params.get("day_of_week", "*"),
                timezone=params.get("timezone", self.default_timezone),
            )

        else:
            raise ValueError(f"Unsupported schedule type: {schedule_type}")

    def _apply_user_preferences(
        self,
        schedule_params: Optional[dict[str, JSONValue]],
        user_preferences: dict[str, JSONValue],
    ) -> dict[str, JSONValue]:
        """Apply user preferences to scheduling parameters."""
        params = schedule_params.copy() if schedule_params else {}

        # Apply quiet hours
        if "quiet_hours" in user_preferences:
            quiet_hours_data = user_preferences["quiet_hours"]
            if isinstance(quiet_hours_data, dict):
                quiet_hours = cast("QuietHoursPreferences", quiet_hours_data)
                current_hour = datetime.now(self.default_timezone).hour

                if isinstance(quiet_hours["start"], int) and isinstance(
                    quiet_hours["end"], int
                ):
                    quiet_start = quiet_hours["start"]
                    quiet_end = quiet_hours["end"]

                    # Check if current time is in quiet hours
                    if self._is_in_quiet_hours(current_hour, quiet_start, quiet_end):
                        # Schedule for after quiet hours
                        if quiet_start > quiet_end:
                            # Spans midnight
                            if current_hour >= quiet_start:
                                # Schedule for tomorrow after quiet hours end
                                params["delay"] = (24 - current_hour + quiet_end) * 3600
                            else:
                                # Schedule for today after quiet hours end
                                params["delay"] = (quiet_end - current_hour) * 3600
                        else:
                            # Normal quiet hours
                            if current_hour >= quiet_start:
                                # Schedule for tomorrow after quiet hours end
                                params["delay"] = (24 - current_hour + quiet_end) * 3600
                            else:
                                # Schedule for today after quiet hours end
                                params["delay"] = (quiet_end - current_hour) * 3600

        # Apply preferred scheduling windows
        if "preferred_hours" in user_preferences:
            preferred_hours_data = user_preferences["preferred_hours"]
            if isinstance(preferred_hours_data, list):
                preferred_hours = [
                    int(hour)
                    for hour in preferred_hours_data
                    if isinstance(hour, (int, float))
                ]
                current_hour = datetime.now(self.default_timezone).hour

                if not self._is_in_preferred_hours(current_hour, preferred_hours):
                    # Schedule for next preferred hour
                    next_hour = self._get_next_preferred_hour(
                        current_hour, preferred_hours
                    )
                    delay = (next_hour - current_hour) * 3600
                    current_delay = cast("int", params.get("delay", 0))
                    params["delay"] = current_delay + delay

        return params

    def _is_in_quiet_hours(
        self, current_hour: int, quiet_start: int, quiet_end: int
    ) -> bool:
        """Check if current hour is in quiet hours."""
        if quiet_start > quiet_end:
            # Spans midnight (e.g., 22:00 to 08:00)
            return current_hour >= quiet_start or current_hour < quiet_end
        else:
            # Normal quiet hours (e.g., 01:00 to 06:00)
            return quiet_start <= current_hour < quiet_end

    def _is_in_preferred_hours(
        self, current_hour: int, preferred_hours: list[int]
    ) -> bool:
        """Check if current hour is in preferred scheduling hours."""
        return current_hour in preferred_hours

    def _get_next_preferred_hour(
        self, current_hour: int, preferred_hours: list[int]
    ) -> int:
        """Get the next preferred hour for scheduling."""
        preferred_hours_sorted = sorted(preferred_hours)

        for hour in preferred_hours_sorted:
            if hour > current_hour:
                return hour

        # If no preferred hour left today, return first hour of tomorrow
        return preferred_hours_sorted[0] + 24

    async def _execute_scheduled_task(self, scheduled_task: ScheduledTask) -> None:
        """Execute a scheduled task."""
        try:
            # Update task status and timing
            scheduled_task.status = TaskStatus.RUNNING
            scheduled_task.last_run = datetime.now(self.default_timezone)
            scheduled_task.run_count += 1

            # Submit to load balancer
            success = await self.load_balancer.submit_task(scheduled_task)

            if success:
                scheduled_task.status = TaskStatus.COMPLETED
                self.metrics["completed_tasks"] += 1
            else:
                scheduled_task.status = TaskStatus.FAILED
                scheduled_task.failure_count += 1
                self.metrics["failed_tasks"] += 1

                # Check if retry is needed
                if scheduled_task.failure_count < scheduled_task.task_def.max_retries:
                    await self._schedule_retry(scheduled_task)

            # Update next run time for recurring tasks
            if scheduled_task.trigger and hasattr(
                scheduled_task.trigger, "get_next_fire_time"
            ):
                next_fire = scheduled_task.trigger.get_next_fire_time(
                    datetime.now(self.default_timezone), self.default_timezone
                )
                if isinstance(next_fire, datetime):
                    scheduled_task.next_run = next_fire

            # Store updated task
            await self._store_task(scheduled_task)

            # Add to history
            self._add_to_history(scheduled_task)

        except Exception as e:
            logger.error(
                f"Error executing scheduled task {scheduled_task.task_def.id}: {e}"
            )
            scheduled_task.status = TaskStatus.FAILED
            scheduled_task.last_error = str(e)
            await self._store_task(scheduled_task)

    async def _schedule_retry(self, scheduled_task: ScheduledTask) -> None:
        """Schedule task retry with exponential backoff."""
        retry_delay = scheduled_task.task_def.retry_delay * (
            2 ** (scheduled_task.failure_count - 1)
        )

        # Cap retry delay
        max_retry_delay = 3600  # 1 hour
        retry_delay = min(retry_delay, max_retry_delay)

        retry_time = datetime.now(self.default_timezone) + timedelta(
            seconds=retry_delay
        )

        scheduled_task.status = TaskStatus.RETRYING

        # Schedule retry
        retry_trigger = DateTrigger(run_date=retry_time) if DateTrigger else None
        self.scheduler.add_job(
            self._execute_scheduled_task,
            trigger=retry_trigger,
            run_date=retry_time,  # Fallback for when DateTrigger is None
            args=[scheduled_task],
            id=f"{scheduled_task.task_def.id}_retry_{scheduled_task.failure_count}",
            max_instances=1,
        )

        logger.info(
            "Scheduled retry for task %s in %d seconds",
            scheduled_task.task_def.id,
            retry_delay,
        )

    async def cancel_task(self, task_id: str) -> bool:
        """Cancel a scheduled task."""
        try:
            # Remove from scheduler
            if self.scheduler.get_job(task_id):
                self.scheduler.remove_job(task_id)

            # Update task status
            if task_id in self.tasks:
                self.tasks[task_id].status = TaskStatus.CANCELLED
                self.tasks[task_id].is_active = False
                await self._store_task(self.tasks[task_id])

            # Remove from Redis
            await self.redis.delete(f"scheduled_task:{task_id}")

            logger.info(f"Task {task_id} cancelled successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to cancel task {task_id}: {e}")
            return False

    async def get_task_status(self, task_id: str) -> Optional[dict[str, JSONValue]]:
        """Get status of a specific task."""
        try:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                return {
                    "id": task.task_def.id,
                    "name": task.task_def.name,
                    "status": task.status.value,
                    "priority": task.task_def.priority.value,
                    "created_at": task.created_at.isoformat(),
                    "scheduled_at": task.scheduled_at.isoformat()
                    if task.scheduled_at
                    else None,
                    "last_run": task.last_run.isoformat() if task.last_run else None,
                    "next_run": task.next_run.isoformat() if task.next_run else None,
                    "run_count": task.run_count,
                    "failure_count": task.failure_count,
                    "last_error": task.last_error,
                    "is_active": task.is_active,
                    "tags": cast("list[JSONValue]", task.task_def.tags),
                }
            else:
                # Try to get from Redis
                return await self.redis.get_json(f"scheduled_task:{task_id}")

        except Exception as e:
            logger.error(f"Error getting task status: {e}")
            return None

    async def get_tasks_by_tag(self, tag: str) -> list[dict[str, JSONValue]]:
        """Get all tasks with a specific tag."""
        try:
            tagged_tasks = []
            for task in self.tasks.values():
                if tag in task.task_def.tags:
                    task_status = await self.get_task_status(task.task_def.id)
                    if task_status:
                        tagged_tasks.append(task_status)

            return tagged_tasks

        except Exception as e:
            logger.error(f"Error getting tasks by tag: {e}")
            return []

    async def get_user_tasks(self, user_id: int) -> list[dict[str, JSONValue]]:
        """Get all tasks for a specific user."""
        try:
            user_tasks = []
            for task in self.tasks.values():
                # Check if task belongs to user (assuming user_id is in kwargs or tags)
                if (
                    str(user_id) in task.task_def.tags
                    or task.task_def.kwargs.get("user_id") == user_id
                ):
                    task_status = await self.get_task_status(task.task_def.id)
                    if task_status:
                        user_tasks.append(task_status)

            return user_tasks

        except Exception as e:
            logger.error(f"Error getting user tasks: {e}")
            return []

    def get_service_status(self) -> dict[str, JSONValue]:
        """Get overall service status."""
        return {
            "scheduler_running": self.scheduler.running,
            "total_tasks": len(self.tasks),
            "active_tasks": sum(1 for task in self.tasks.values() if task.is_active),
            "load_balancer": self.load_balancer.get_load_status(),
            "metrics": self.metrics,
        }

    async def _store_task(self, scheduled_task: ScheduledTask) -> None:
        """Store task in Redis."""
        try:
            task_data = {
                "id": scheduled_task.task_def.id,
                "name": scheduled_task.task_def.name,
                "status": scheduled_task.status.value,
                "priority": scheduled_task.task_def.priority.value,
                "schedule_type": scheduled_task.schedule_type.value,
                "created_at": scheduled_task.created_at.isoformat(),
                "scheduled_at": scheduled_task.scheduled_at.isoformat()
                if scheduled_task.scheduled_at
                else None,
                "last_run": scheduled_task.last_run.isoformat()
                if scheduled_task.last_run
                else None,
                "next_run": scheduled_task.next_run.isoformat()
                if scheduled_task.next_run
                else None,
                "run_count": scheduled_task.run_count,
                "failure_count": scheduled_task.failure_count,
                "last_error": scheduled_task.last_error,
                "is_active": scheduled_task.is_active,
                "tags": scheduled_task.task_def.tags,
            }

            await self.redis.set_json(
                f"scheduled_task:{scheduled_task.task_def.id}",
                task_data,
                expire=86400 * 7,
            )

        except Exception as e:
            logger.error(f"Error storing task in Redis: {e}")

    def _add_to_history(self, scheduled_task: ScheduledTask) -> None:
        """Add task execution to history."""
        history_entry: TaskHistoryEntry = {
            "task_id": scheduled_task.task_def.id,
            "task_name": scheduled_task.task_def.name,
            "status": scheduled_task.status.value,
            "execution_time": scheduled_task.last_run.isoformat()
            if scheduled_task.last_run
            else None,
            "run_count": scheduled_task.run_count,
            "failure_count": scheduled_task.failure_count,
        }

        self.task_history.append(history_entry)

        # Trim history if too large
        if len(self.task_history) > self.max_history_size:
            self.task_history = self.task_history[-self.max_history_size :]

    async def _cleanup_old_tasks(self) -> None:
        """Clean up old completed or failed tasks."""
        try:
            cutoff_time = datetime.now(self.default_timezone) - timedelta(days=7)

            tasks_to_remove = []
            for task_id, task in self.tasks.items():
                if (
                    not task.is_active
                    and task.last_run
                    and task.last_run < cutoff_time
                    and task.status
                    in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]
                ):
                    tasks_to_remove.append(task_id)

            for task_id in tasks_to_remove:
                del self.tasks[task_id]
                await self.redis.delete(f"scheduled_task:{task_id}")

            if tasks_to_remove:
                logger.info(f"Cleaned up {len(tasks_to_remove)} old tasks")

        except Exception as e:
            logger.error(f"Error during task cleanup: {e}")

    async def _update_metrics(self) -> None:
        """Update service metrics."""
        try:
            # Calculate average execution time (simplified)
            if self.task_history:
                recent_tasks = [
                    task for task in self.task_history if task["status"] == "completed"
                ][-100:]
                if recent_tasks:
                    # This would need actual execution time tracking in a real
                    # implementation. For now, we use a placeholder value
                    self.metrics["average_execution_time"] = 0.0

            logger.debug(f"Updated metrics: {self.metrics}")

        except Exception as e:
            logger.error(f"Error updating metrics: {e}")


# Global service instance
smart_scheduling_service: Union[SmartSchedulingService, None] = None


def get_smart_scheduling_service(
    redis_service: RedisService, max_concurrent_tasks: int = 10
) -> SmartSchedulingService:
    """Get or create the smart scheduling service instance."""
    global smart_scheduling_service
    if smart_scheduling_service is None:
        smart_scheduling_service = SmartSchedulingService(
            redis_service, max_concurrent_tasks
        )
    return smart_scheduling_service
