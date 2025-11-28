"""Background memory task processing service with comprehensive typing.

This service handles background processing of memory tasks including:
- Memory implication and relationship detection
- Automatic categorization and tagging
- Contextual analysis and semantic processing
- Background cleanup and optimization
- Memory relationship graph building

This implementation uses strict Union types instead of TypedDict for better type safety.
"""

import asyncio
import contextlib
import json
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.memory import Memory
from src.core.services.embedding_service import EmbeddingService
from src.core.services.llm_service import LLMService
from src.core.types.service_types import ServiceResponse
from src.core.types.shared_types import JSONObject, MemoryID, UserID
from src.infrastructure.database.service import get_session
from src.memory.memory.service import MemoryService

logger = logging.getLogger(__name__)


class TaskPriority(Enum):
    """Task priority levels."""

    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


class TaskStatus(Enum):
    """Task execution status."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ImplicationType(Enum):
    """Types of memory implications."""

    TEMPORAL = "temporal"  # Time-based relationships
    CAUSAL = "causal"  # Cause-effect relationships
    SEMANTIC = "semantic"  # Semantic similarity
    CONTEXTUAL = "contextual"  # Context-based relationships
    EMOTIONAL = "emotional"  # Emotional connections
    REFRENTIAL = "referential"  # References to other memories


@dataclass
class MemoryTask:
    """Background memory processing task."""

    task_id: str
    task_type: str
    memory_id: MemoryID
    user_id: UserID
    priority: TaskPriority
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    task_data: dict[str, Union[str, int, float, bool, list, dict]] = field(
        default_factory=dict
    )


@dataclass
class ImplicationResult:
    """Result of memory implication analysis."""

    source_memory_id: MemoryID
    target_memory_id: MemoryID
    implication_type: ImplicationType
    confidence: float
    context: str
    metadata: dict[str, Union[str, int, float, bool]]
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProcessingMetrics:
    """Memory processing metrics."""

    tasks_processed: int
    tasks_failed: int
    average_processing_time: float
    implications_created: int
    memories_analyzed: int
    queue_size: int
    processing_rate: float  # tasks per minute
    error_rate: float  # percentage


@dataclass
class ImportanceFactors:
    """Factors indicating message importance."""

    has_indicator: bool
    has_mentions: bool
    is_question: bool
    is_admin: bool


@dataclass
class ImportantSegment:
    """An important segment extracted from a message."""

    message: JSONObject  # Replaces TypedBufferedMessage
    text: str
    user_id: int
    timestamp: datetime
    importance_factors: ImportanceFactors


@dataclass
class RelationshipData:
    """Data about relationships between users."""

    from_user: int
    to_user: int
    relationship_type: str
    interaction_style: str


@dataclass
class MemoryTaskMetadata:
    """Metadata for memory tasks."""

    extracted_at: datetime
    importance_factors: list[str]
    context_words: list[str]
    emotional_signals: list[str]
    relationships_detected: int
    processing_priority: str
    llm_model_used: str
    confidence_score: float


@dataclass
class ChatClassification:
    """Classification of chat content."""

    chat_type: str
    primary_topics: list[str]
    participant_roles: dict[int, str]
    emotional_tone: str
    activity_level: str
    importance_score: float
    key_entities: list[str]
    relationships: list[RelationshipData]


class MemoryImplicationError(Exception):
    """Custom exception for memory implication errors."""

    def __init__(
        self,
        message: str,
        memory_id: Optional[MemoryID] = None,
        task_type: Optional[str] = None,
    ):
        super().__init__(message)
        self.memory_id = memory_id
        self.task_type = task_type


class MemoryImplicator:
    """Background memory processing and implication service."""

    def __init__(
        self,
        llm_service: LLMService,
        embedding_service: EmbeddingService,
        max_concurrent_tasks: int = 5,
        task_timeout: int = 300,
    ):
        """
        Initialize memory implicator.

        Args:
            llm_service: LLM service for analysis
            embedding_service: Embedding service for semantic analysis
            max_concurrent_tasks: Maximum concurrent processing tasks
            task_timeout: Task timeout in seconds
        """
        self.llm_service = llm_service
        self.embedding_service = embedding_service
        self.max_concurrent_tasks = max_concurrent_tasks
        self.task_timeout = task_timeout

        # Task queues and processing state
        self.task_queue: asyncio.Queue[MemoryTask] = asyncio.Queue()
        self.processing_tasks: set[str] = set()
        self.completed_tasks: deque[MemoryTask] = deque(maxlen=1000)
        self.failed_tasks: deque[MemoryTask] = deque(maxlen=500)

        # Metrics and monitoring
        self.metrics = ProcessingMetrics(
            tasks_processed=0,
            tasks_failed=0,
            average_processing_time=0.0,
            implications_created=0,
            memories_analyzed=0,
            queue_size=0,
            processing_rate=0.0,
            error_rate=0.0,
        )

        self.processing_times: deque[float] = deque(maxlen=100)
        self.last_metrics_update = datetime.utcnow()

        # Background processing
        self.background_task: Optional[asyncio.Task] = None
        self.is_running = False

    async def start(self) -> ServiceResponse:
        """
        Start the background memory processing service.

        Returns:
            ServiceResponse with start result
        """
        try:
            if self.is_running:
                return ServiceResponse(
                    success=False,
                    error="Memory implicator is already running",
                    message="Service already started",
                )

            self.is_running = True
            self.background_task = asyncio.create_task(self._background_processor())

            logger.info("Memory implicator service started")
            return ServiceResponse(
                success=True,
                data={
                    "status": "running",
                    "max_concurrent_tasks": self.max_concurrent_tasks,
                },
                message="Memory implicator service started successfully",
            )

        except Exception as e:
            logger.error(f"Error starting memory implicator: {e!s}")
            return ServiceResponse(
                success=False,
                error=str(e),
                message="Failed to start memory implicator service",
            )

    async def stop(self) -> ServiceResponse:
        """
        Stop the background memory processing service.

        Returns:
            ServiceResponse with stop result
        """
        try:
            if not self.is_running:
                return ServiceResponse(
                    success=False,
                    error="Memory implicator is not running",
                    message="Service not started",
                )

            self.is_running = False

            if self.background_task:
                self.background_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self.background_task

            # Wait for processing tasks to complete
            while self.processing_tasks:
                await asyncio.sleep(0.1)

            logger.info("Memory implicator service stopped")
            return ServiceResponse(
                success=True,
                data={"status": "stopped", "final_metrics": self._get_metrics_dict()},
                message="Memory implicator service stopped successfully",
            )

        except Exception as e:
            logger.error(f"Error stopping memory implicator: {e!s}")
            return ServiceResponse(
                success=False,
                error=str(e),
                message="Failed to stop memory implicator service",
            )

    async def submit_task(
        self,
        session: AsyncSession,
        task_type: str,
        memory_id: MemoryID,
        user_id: UserID,
        priority: TaskPriority = TaskPriority.NORMAL,
        task_data: Optional[dict[str, Any]] = None,
    ) -> ServiceResponse:
        """
        Submit a memory processing task.

        Args:
            session: Database session
            task_type: Type of task to execute
            memory_id: Memory ID to process
            user_id: User ID
            priority: Task priority
            task_data: Additional task data

        Returns:
            ServiceResponse with submission result
        """
        try:
            # Verify memory exists
            memory_result = await session.execute(
                select(Memory).where(Memory.id == memory_id)
            )
            memory = memory_result.scalar_one_or_none()

            if not memory:
                return ServiceResponse(
                    success=False,
                    error=f"Memory {memory_id} not found",
                    message="Memory not found",
                )

            # Create task
            task = MemoryTask(
                task_id=f"{task_type}_{memory_id}_{datetime.utcnow().timestamp()}",
                task_type=task_type,
                memory_id=memory_id,
                user_id=user_id,
                priority=priority,
                task_data=task_data or {},
            )

            # Add to queue
            await self.task_queue.put(task)

            logger.info(f"Submitted task {task.task_id} for memory {memory_id}")

            return ServiceResponse(
                success=True,
                data={
                    "task_id": task.task_id,
                    "task_type": task_type,
                    "memory_id": memory_id,
                    "priority": priority.value,
                    "queue_size": self.task_queue.qsize(),
                },
                message="Task submitted successfully",
            )

        except Exception as e:
            logger.error(f"Error submitting task: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to submit task"
            )

    async def process_messages(self, messages: list[JSONObject]) -> None:
        """
        Process a batch of messages and create memory tasks.

        Args:
            messages: List of message dictionaries
        """
        if not messages:
            return

        logger.info(f"Processing {len(messages)} messages through memory implicator")

        try:
            # Step 1: Classify the chat content
            classification = await self._classify_chat_content(messages)

            # Step 2: Extract important segments and entities
            important_segments = await self._extract_important_segments(
                messages, classification
            )

            # Step 3: Generate memory tasks
            memory_tasks = await self._generate_memory_tasks(
                important_segments, classification
            )

            # Step 4: Submit tasks for background processing

            async for session in get_session():
                for task in memory_tasks:
                    await self.submit_task(
                        session=session,
                        task_type="memory_creation",
                        memory_id=0,  # Will be created during task execution
                        user_id=task.user_id,
                        priority=TaskPriority.NORMAL,
                        task_data={
                            "content": task.content,
                            "category": task.category,
                            "importance": task.importance,
                            "related_users": task.related_users,
                            "metadata": task.metadata,
                        },
                    )

            logger.info(
                f"Processed {len(messages)} messages, created "
                f"{len(memory_tasks)} memory tasks"
            )

        except Exception as e:
            logger.error(f"Error in memory implicator: {e}")
            raise

    async def _classify_chat_content(
        self, messages: list[JSONObject]
    ) -> ChatClassification:
        """
        Classify the overall content and context of the chat messages.

        Args:
            messages: List of message dictionaries

        Returns:
            Chat classification result
        """
        # Prepare message context for classification
        message_context = []
        participant_map = {}

        for msg in messages:
            user_name = (
                msg.get("first_name")
                or msg.get("username")
                or f"User{msg.get('user_id', 0)}"
            )
            participant_map[msg.get("user_id", 0)] = user_name

            # Truncate very long messages
            text = msg.get("text", "")
            text = text[:500] + "..." if len(text) > 500 else text
            message_context.append(f"{user_name}: {text}")

        context_text = "\n".join(message_context)

        # Determine chat type based on number of participants
        unique_users = len({msg.get("user_id", 0) for msg in messages})
        if unique_users == 2:
            chat_type = "personal"
        elif unique_users <= 5:
            chat_type = "small_group"
        else:
            chat_type = "large_group"

        # Use LLM for classification
        prompt = f"""Analyze this chat conversation and provide classification:

Chat Type: {chat_type}
Number of Participants: {unique_users}

Conversation:
{context_text}

Provide JSON response with:
{{
    "primary_topics": ["topic1", "topic2"],
    "participant_roles": {{
        "user_id": "role_description"
    }},
    "emotional_tone": "positive/negative/neutral/mixed",
    "activity_level": "high/medium/low",
    "importance_score": 0.0-1.0,
    "key_entities": ["entity1", "entity2"],
    "relationships": [
        {{
            "from_user": user_id,
            "to_user": user_id,
            "relationship_type": "friend/family/coworker/other",
            "interaction_style": "formal/casual/intimate"
        }}
    ]
}}

Use user_ids from the conversation for participant_roles and relationships."""

        try:
            response = await self.llm_service.generate_response(
                prompt=prompt, max_tokens=1000, temperature=0.3
            )

            if response:
                data = json.loads(response)

                # Parse relationships
                relationships = [
                    RelationshipData(
                        from_user=rel_data.get("from_user", 0),
                        to_user=rel_data.get("to_user", 0),
                        relationship_type=rel_data.get("relationship_type", "other"),
                        interaction_style=rel_data.get("interaction_style", "casual"),
                    )
                    for rel_data in data.get("relationships", [])
                ]

                return ChatClassification(
                    chat_type=chat_type,
                    primary_topics=data.get("primary_topics", []),
                    participant_roles={
                        int(k): v for k, v in data.get("participant_roles", {}).items()
                    },
                    emotional_tone=data.get("emotional_tone", "neutral"),
                    activity_level=data.get("activity_level", "medium"),
                    importance_score=float(data.get("importance_score", 0.5)),
                    key_entities=data.get("key_entities", []),
                    relationships=relationships,
                )

        except Exception as e:
            logger.error(f"Error classifying chat content: {e}")

        # Return basic classification on error
        return ChatClassification(
            chat_type=chat_type,
            primary_topics=["general"],
            participant_roles={},
            emotional_tone="neutral",
            activity_level="medium",
            importance_score=0.5,
            key_entities=[],
            relationships=[],
        )

    async def _extract_important_segments(
        self, messages: list[JSONObject], classification: ChatClassification
    ) -> list[ImportantSegment]:
        """
        Extract important segments from messages for memory creation.

        Args:
            messages: List of message dictionaries
            classification: Chat classification result

        Returns:
            List of important segments
        """
        # Filter messages based on importance indicators
        important_indicators = [
            "love",
            "hate",
            "important",
            "remember",
            "never forget",
            "decision",
            "choose",
            "finally",
            "success",
            "failure",
            "happy",
            "sad",
            "angry",
            "worried",
            "excited",
        ]

        segments: list[ImportantSegment] = []

        for msg in messages:
            # Check for importance indicators
            text_lower = msg.get("text", "").lower()
            has_indicator = any(
                indicator in text_lower for indicator in important_indicators
            )

            # Check for mentions (indicates social importance)
            has_mentions = "@" in msg.get("text", "") or "mention" in text_lower

            # Check for questions (may indicate important information seeking)
            is_question = "?" in msg.get("text", "")

            # Check for admin messages
            is_admin = msg.get("is_admin", False)

            # Determine if message is important
            is_important = (
                has_indicator
                or has_mentions
                or is_question
                or is_admin
                or classification.importance_score > 0.7
            )

            if is_important:
                importance_factors = ImportanceFactors(
                    has_indicator=has_indicator,
                    has_mentions=has_mentions,
                    is_question=is_question,
                    is_admin=is_admin,
                )

                segments.append(
                    ImportantSegment(
                        message=msg,
                        text=msg.get("text", ""),
                        user_id=msg.get("user_id", 0),
                        timestamp=msg.get("timestamp") or datetime.utcnow(),
                        importance_factors=importance_factors,
                    )
                )

        return segments

    async def _generate_memory_tasks(
        self, segments: list[ImportantSegment], classification: ChatClassification
    ) -> list[MemoryTask]:
        """
        Generate memory tasks from important segments.

        Args:
            segments: List of important segments
            classification: Chat classification result

        Returns:
            List of memory tasks
        """
        tasks = []

        # Process segments in batches to handle large conversations
        for i in range(0, len(segments), 10):
            batch = segments[i : i + 10]
            batch_tasks = await self._process_segment_batch(batch, classification)
            tasks.extend(batch_tasks)

        return tasks

    async def _process_segment_batch(
        self, segments: list[ImportantSegment], classification: ChatClassification
    ) -> list[MemoryTask]:
        """
        Process a batch of segments and generate memory tasks.

        Args:
            segments: List of important segments
            classification: Chat classification result

        Returns:
            List of memory tasks
        """
        # Prepare batch context
        batch_text = []
        for segment in segments:
            user_name = (
                segment.message.get("first_name")
                or segment.message.get("username")
                or f"User{segment.message.get('user_id', 0)}"
            )
            batch_text.append(f"{user_name}: {segment.text}")

        context = "\n".join(batch_text)

        # Generate memory tasks using LLM
        prompt = f"""Analyze this conversation segment and create memory tasks.

Context:
Chat Type: {classification.chat_type}
Primary Topics: {", ".join(classification.primary_topics)}
Importance Score: {classification.importance_score}

Conversation Segment:
{context}

Create memory tasks in this JSON format:
{{
    "tasks": [
        {{
            "task_type": "create",
            "content": "specific content to remember",
            "category": (
                    "person/event/emotion/interest/fact/skill/goal/problem/"
                    "location/relationship/decision/question/conflict"
                ),
            "importance": "critical/high/medium/low/minimal",
            "related_users": [user_ids],
            "key_entities": ["entity1", "entity2"],
            "memory_reason": "why this is important to remember"
        }}
    ]
}}

Guidelines:
- Only create tasks for genuinely important information
- Focus on relationships, decisions, emotional moments, and important facts
- Don't create tasks for casual greetings or trivial conversation
- Include user_ids from the conversation"""

        try:
            response = await self.llm_service.generate_response(
                prompt=prompt, max_tokens=2000, temperature=0.2
            )

            if not response:
                return []

            data = json.loads(response)
            raw_tasks = data.get("tasks", [])

            tasks: list[MemoryTask] = []
            for task_data in raw_tasks:
                # Get related users from the segment
                related_users = list({segment.user_id for segment in segments})

                task = MemoryTask(
                    task_id=f"memory_task_{datetime.utcnow().timestamp()}_{len(tasks)}",
                    task_type=task_data.get("task_type", "create"),
                    memory_id=0,  # Will be created during task execution
                    user_id=related_users[0] if related_users else 0,
                    priority=TaskPriority.NORMAL,
                    task_data={
                        "content": task_data.get("content", ""),
                        "category": task_data.get("category", "fact"),
                        "importance": task_data.get("importance", "medium"),
                        "related_users": related_users,
                        "key_entities": task_data.get("key_entities", []),
                        "memory_reason": task_data.get("memory_reason", ""),
                        "chat_id": segments[0].message.get("chat_id", 0),
                        "metadata": MemoryTaskMetadata(
                            extracted_at=datetime.utcnow(),
                            importance_factors=[],
                            context_words=[],
                            emotional_signals=[classification.emotional_tone],
                            relationships_detected=len(classification.relationships),
                            processing_priority="normal",
                            llm_model_used="gpt-4o-mini",
                            confidence_score=0.5,
                        ).__dict__,
                    },
                )
                tasks.append(task)

            return tasks

        except Exception as e:
            logger.error(f"Error generating memory tasks: {e}")
            return []

    async def _background_processor(self) -> None:
        """Background task processor main loop."""
        logger.info("Background memory processor started")

        while self.is_running:
            try:
                # Process tasks with concurrency limit
                # Note: try-except around main loop is necessary for error handling,
                # not within inner loops
                tasks = []
                # Collect tasks without try-except by checking queue size first
                queue_size = self.task_queue.qsize()
                slots_available = min(
                    self.max_concurrent_tasks - len(tasks),
                    self.max_concurrent_tasks - len(self.processing_tasks),
                )

                # Take only as many tasks as we have slots for
                for _ in range(min(queue_size, slots_available)):
                    task = self.task_queue.get_nowait()
                    tasks.append(task)
                    self.processing_tasks.add(task.task_id)

                if tasks:
                    # Process tasks concurrently
                    await asyncio.gather(
                        *[self._process_task(task) for task in tasks],
                        return_exceptions=True,
                    )

                # Brief sleep to prevent busy waiting
                await asyncio.sleep(0.1)

            except Exception as e:  # noqa: PERF203
                # Exception handler for main loop - necessary for background service
                # stability
                logger.error(f"Error in background processor: {e!s}")
                await asyncio.sleep(1)

        logger.info("Background memory processor stopped")

    async def _process_task(self, task: MemoryTask) -> None:
        """
        Process a single memory task.

        Args:
            task: Memory task to process
        """
        start_time = datetime.utcnow()
        task.status = TaskStatus.PROCESSING
        task.started_at = start_time

        try:
            # Get database session

            async for session in get_session():
                # Execute task based on type
                if task.task_type == "memory_creation":
                    await self._process_memory_creation(session, task)
                else:
                    raise MemoryImplicationError(
                        f"Unknown task type: {task.task_type}",
                        task.memory_id,
                        task.task_type,
                    )

                # Mark as completed
                task.status = TaskStatus.COMPLETED
                task.completed_at = datetime.utcnow()

                # Update metrics
                processing_time = (task.completed_at - start_time).total_seconds()
                self.processing_times.append(processing_time)
                self.metrics.tasks_processed += 1

                # Add to completed tasks
                self.completed_tasks.append(task)

                logger.info(f"Completed task {task.task_id} in {processing_time:.2f}s")

        except Exception as e:
            # Handle task failure
            task.status = TaskStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.utcnow()
            task.retry_count += 1

            # Update metrics
            self.metrics.tasks_failed += 1

            # Add to failed tasks
            self.failed_tasks.append(task)

            logger.error(f"Task {task.task_id} failed: {e!s}")

            # Retry if below max retries
            if task.retry_count < task.max_retries:
                task.status = TaskStatus.PENDING
                task.error_message = None
                await self.task_queue.put(task)
                logger.info(
                    f"Retrying task {task.task_id} (attempt {task.retry_count + 1})"
                )

        finally:
            # Remove from processing tasks
            self.processing_tasks.discard(task.task_id)

    async def _process_memory_creation(
        self, session: AsyncSession, task: MemoryTask
    ) -> None:
        """
        Process memory creation task.

        Args:
            session: Database session
            task: Memory task
        """
        task_data = task.task_data
        content = task_data.get("content", "")
        task_data.get("category", "fact")
        importance_str = task_data.get("importance", "medium")

        # Convert importance to numeric value
        importance_map = {
            "critical": 900,
            "high": 700,
            "medium": 500,
            "low": 300,
            "minimal": 100,
        }
        importance_value = importance_map.get(importance_str, 500)

        # Create memory using memory service

        memory_service = MemoryService(session)

        memory = await memory_service.create_memory(
            simple_content=content[:100],  # Use first 100 chars as simple content
            full_content=content,
            importance=importance_value,
            created_by=task.user_id,
            category_ids=[],  # Let memory service handle categories automatically
        )

        logger.info(f"Created memory {memory.id} from task {task.task_id}")

    def _get_metrics_dict(self) -> dict[str, Union[str, int, float, bool]]:
        """Get metrics as dictionary."""
        return {
            "tasks_processed": self.metrics.tasks_processed,
            "tasks_failed": self.metrics.tasks_failed,
            "average_processing_time": round(self.metrics.average_processing_time, 2),
            "implications_created": self.metrics.implications_created,
            "memories_analyzed": self.metrics.memories_analyzed,
            "queue_size": self.task_queue.qsize(),
            "processing_rate": round(self.metrics.processing_rate, 2),
            "error_rate": round(self.metrics.error_rate, 2),
            "processing_tasks": len(self.processing_tasks),
            "max_concurrent_tasks": self.max_concurrent_tasks,
            "is_running": self.is_running,
            "last_updated": self.last_metrics_update.isoformat(),
        }
