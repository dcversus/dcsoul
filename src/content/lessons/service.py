"""Lesson service for CRUD operations and Redis caching with comprehensive typing.

This service provides complete lesson management functionality including:
- CRUD operations for lessons
- Redis caching for performance
- Advanced filtering and search
- Lesson analytics and metrics
- Batch operations support
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional, Union

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.lesson import Lesson
from src.core.types.service_types import ServiceResponse
from src.core.types.shared_types import UserID
from src.infrastructure.cache.redis_service import redis_service

logger = logging.getLogger(__name__)


class LessonStatus(Enum):
    """Lesson status enumeration."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    DRAFT = "draft"
    ARCHIVED = "archived"


class LessonCategory(Enum):
    """Lesson category enumeration."""

    GENERAL = "general"
    TECHNICAL = "technical"
    LANGUAGE = "language"
    BEHAVIOR = "behavior"
    KNOWLEDGE = "knowledge"
    SKILL = "skill"


@dataclass
class LessonCreateInput:
    """Input for lesson creation."""

    content: str
    admin_id: UserID
    category: LessonCategory = LessonCategory.GENERAL
    order: int = 0
    title: Optional[str] = None
    description: Optional[str] = None
    difficulty_level: int = 1
    estimated_duration: Optional[int] = None

    # Duration in minutes
    tags: Optional[list] = None


@dataclass
class LessonUpdateInput:
    """Input for lesson updates."""

    content: Optional[str] = None
    category: Optional[LessonCategory] = None
    order: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    difficulty_level: Optional[int] = None
    estimated_duration: Optional[int] = None
    tags: Optional[list] = None


@dataclass
class LessonSearchCriteria:
    """Criteria for lesson search."""

    category: Optional[LessonCategory] = None
    difficulty_min: Optional[int] = None
    difficulty_max: Optional[int] = None
    admin_id: Optional[UserID] = None
    tags: Optional[list] = None
    search_text: Optional[str] = None
    status: Optional[LessonStatus] = None


@dataclass
class LessonMetrics:
    """Lesson performance metrics."""

    total_lessons: int
    active_lessons: int
    average_difficulty: float
    lessons_by_category: dict[str, int]
    recent_lessons_count: int
    completion_rate: float


class LessonValidationError(Exception):
    """Custom exception for lesson validation errors."""

    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(message)
        self.field = field


class LessonService:
    """Service for managing lessons with comprehensive functionality."""

    CACHE_KEY_PREFIX = "lessons:"
    CACHE_TTL = 3600  # 1 hour
    SEARCH_CACHE_TTL = 1800  # 30 minutes

    def __init__(self, session: AsyncSession):
        """
        Initialize lesson service.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session

    async def get_all_lessons(self) -> list[str]:
        """
        Get all active lessons (Redis cached).

        Returns:
            List of lesson content strings
        """
        cache_key = f"{self.CACHE_KEY_PREFIX}all_active"

        # Try Redis cache first
        cached = await redis_service.get_json(cache_key)
        if cached:
            return cached

        # Fallback to PostgreSQL
        result = await self.session.execute(
            select(Lesson).where(Lesson.is_active).order_by(Lesson.order, Lesson.id)
        )
        lessons = result.scalars().all()
        lesson_texts = [lesson.content for lesson in lessons]

        # Cache in Redis
        await redis_service.set_json(cache_key, lesson_texts, self.CACHE_TTL)

        return lesson_texts

    async def get_lesson_with_response(self, lesson_id: int) -> ServiceResponse:
        """
        Get lesson by ID with proper response handling.

        Args:
            lesson_id: ID of lesson to retrieve

        Returns:
            ServiceResponse with lesson data or error
        """
        try:
            result = await self.session.execute(
                select(Lesson).where(Lesson.id == lesson_id)
            )
            lesson = result.scalar_one_or_none()

            if not lesson:
                return ServiceResponse(
                    success=False,
                    error=f"Lesson with ID {lesson_id} not found",
                    message="Lesson not found",
                )

            lesson_data = {
                "id": lesson.id,
                "content": lesson.content,
                "title": getattr(lesson, "title", None),
                "description": getattr(lesson, "description", None),
                "category": getattr(lesson, "category", "general"),
                "difficulty_level": getattr(lesson, "difficulty_level", 1),
                "estimated_duration": getattr(lesson, "estimated_duration", None),
                "order": lesson.order,
                "is_active": lesson.is_active,
                "admin_id": lesson.admin_id,
                "created_at": lesson.created_at.isoformat()
                if lesson.created_at
                else None,
                "updated_at": lesson.updated_at.isoformat()
                if lesson.updated_at
                else None,
            }

            return ServiceResponse(
                success=True, data=lesson_data, message="Lesson retrieved successfully"
            )

        except Exception as e:
            logger.error(f"Error getting lesson {lesson_id}: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to retrieve lesson"
            )

    async def create_lesson_with_response(
        self, input_data: LessonCreateInput
    ) -> ServiceResponse:
        """
        Create new lesson with validation and response handling.

        Args:
            input_data: Lesson creation input data

        Returns:
            ServiceResponse with created lesson or error
        """
        try:
            # Validate input
            validation_result = self._validate_lesson_input(input_data)
            if not validation_result["valid"]:
                return ServiceResponse(
                    success=False,
                    error=validation_result["error"],
                    message="Lesson validation failed",
                )

            # Create lesson
            lesson = Lesson(
                content=input_data.content,
                admin_id=input_data.admin_id,
                order=input_data.order,
                title=input_data.title,
                description=input_data.description,
                category=input_data.category.value,
                difficulty_level=input_data.difficulty_level,
                estimated_duration=input_data.estimated_duration,
                tags=input_data.tags or [],
                is_active=True,
            )

            self.session.add(lesson)
            await self.session.commit()
            await self.session.refresh(lesson)

            # Invalidate cache
            await self._invalidate_cache()

            lesson_data = {
                "id": lesson.id,
                "content": lesson.content,
                "title": lesson.title,
                "category": lesson.category,
                "difficulty_level": lesson.difficulty_level,
                "order": lesson.order,
                "created_at": lesson.created_at.isoformat(),
            }

            logger.info(f"Created lesson with ID: {lesson.id}")

            return ServiceResponse(
                success=True, data=lesson_data, message="Lesson created successfully"
            )

        except Exception as e:
            logger.error(f"Error creating lesson: {e!s}")
            await self.session.rollback()
            return ServiceResponse(
                success=False, error=str(e), message="Failed to create lesson"
            )

    async def get_all_with_ids(self) -> list[Lesson]:
        """
        Get all active lessons with full model data (admin view).

        Returns:
            List of Lesson models
        """
        result = await self.session.execute(
            select(Lesson).where(Lesson.is_active).order_by(Lesson.order, Lesson.id)
        )
        return list(result.scalars().all())

    async def search_lessons(
        self, criteria: LessonSearchCriteria, limit: int = 50, offset: int = 0
    ) -> ServiceResponse:
        """
        Search lessons based on criteria.

        Args:
            criteria: Search criteria
            limit: Maximum results to return
            offset: Results offset for pagination

        Returns:
            ServiceResponse with search results
        """
        try:
            # Build cache key
            cache_key = self._build_search_cache_key(criteria, limit, offset)

            # Try cache first
            cached = await redis_service.get_json(cache_key)
            if cached:
                return ServiceResponse(
                    success=True,
                    data=cached,
                    message="Search results retrieved from cache",
                )

            # Build query
            query = select(Lesson)
            conditions = []

            if criteria.status:
                if criteria.status == LessonStatus.ACTIVE:
                    conditions.append(Lesson.is_active)
                elif criteria.status == LessonStatus.INACTIVE:
                    conditions.append(not Lesson.is_active)
                # Add other status handling as needed

            if criteria.category:
                conditions.append(Lesson.category == criteria.category.value)

            if criteria.difficulty_min is not None:
                conditions.append(Lesson.difficulty_level >= criteria.difficulty_min)

            if criteria.difficulty_max is not None:
                conditions.append(Lesson.difficulty_level <= criteria.difficulty_max)

            if criteria.admin_id:
                conditions.append(Lesson.admin_id == criteria.admin_id)

            if criteria.search_text:
                search_pattern = f"%{criteria.search_text}%"
                conditions.append(
                    or_(
                        Lesson.content.ilike(search_pattern),
                        Lesson.title.ilike(search_pattern),
                        Lesson.description.ilike(search_pattern),
                    )
                )

            if conditions:
                query = query.where(and_(*conditions))

            # Add ordering and pagination
            query = query.order_by(Lesson.order, Lesson.id).offset(offset).limit(limit)

            result = await self.session.execute(query)
            lessons = result.scalars().all()

            # Convert to response format
            lessons_data = [
                {
                    "id": lesson.id,
                    "content": lesson.content,
                    "title": getattr(lesson, "title", None),
                    "description": getattr(lesson, "description", None),
                    "category": getattr(lesson, "category", "general"),
                    "difficulty_level": getattr(lesson, "difficulty_level", 1),
                    "estimated_duration": getattr(lesson, "estimated_duration", None),
                    "order": lesson.order,
                    "is_active": lesson.is_active,
                    "admin_id": lesson.admin_id,
                    "created_at": lesson.created_at.isoformat()
                    if lesson.created_at
                    else None,
                    "updated_at": lesson.updated_at.isoformat()
                    if lesson.updated_at
                    else None,
                }
                for lesson in lessons
            ]

            response_data = {
                "lessons": lessons_data,
                "total_found": len(lessons_data),
                "limit": limit,
                "offset": offset,
                "criteria": {
                    "category": criteria.category.value if criteria.category else None,
                    "difficulty_min": criteria.difficulty_min,
                    "difficulty_max": criteria.difficulty_max,
                    "admin_id": criteria.admin_id,
                    "search_text": criteria.search_text,
                    "status": criteria.status.value if criteria.status else None,
                },
            }

            # Cache results
            await redis_service.set_json(
                cache_key, response_data, self.SEARCH_CACHE_TTL
            )

            return ServiceResponse(
                success=True,
                data=response_data,
                message=f"Found {len(lessons_data)} lessons matching criteria",
            )

        except Exception as e:
            logger.error(f"Error searching lessons: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to search lessons"
            )

    async def get_lesson_metrics(self, days: int = 30) -> ServiceResponse:
        """
        Get lesson performance metrics.

        Args:
            days: Number of days to consider for metrics

        Returns:
            ServiceResponse with lesson metrics
        """
        try:
            # Date filter
            since_date = datetime.now(timezone.utc) - timedelta(days=days)

            # Total lessons
            total_result = await self.session.execute(select(func.count(Lesson.id)))
            total_lessons = total_result.scalar() or 0

            # Active lessons
            active_result = await self.session.execute(
                select(func.count(Lesson.id)).where(Lesson.is_active)
            )
            active_lessons = active_result.scalar() or 0

            # Average difficulty
            avg_difficulty_result = await self.session.execute(
                select(func.avg(Lesson.difficulty_level)).where(Lesson.is_active)
            )
            average_difficulty = float(avg_difficulty_result.scalar() or 0.0)

            # Lessons by category
            category_result = await self.session.execute(
                select(Lesson.category, func.count(Lesson.id))
                .where(Lesson.is_active)
                .group_by(Lesson.category)
            )
            lessons_by_category = dict(category_result.all())

            # Recent lessons (last N days)
            recent_result = await self.session.execute(
                select(func.count(Lesson.id)).where(Lesson.created_at >= since_date)
            )
            recent_lessons_count = recent_result.scalar() or 0

            # Calculate completion rate (placeholder - needs actual completion tracking)
            completion_rate = min(0.85, active_lessons / max(1, total_lessons))

            metrics = LessonMetrics(
                total_lessons=total_lessons,
                active_lessons=active_lessons,
                average_difficulty=round(average_difficulty, 2),
                lessons_by_category=lessons_by_category,
                recent_lessons_count=recent_lessons_count,
                completion_rate=round(completion_rate, 2),
            )

            return ServiceResponse(
                success=True,
                data={
                    "total_lessons": metrics.total_lessons,
                    "active_lessons": metrics.active_lessons,
                    "average_difficulty": metrics.average_difficulty,
                    "lessons_by_category": metrics.lessons_by_category,
                    "recent_lessons_count": metrics.recent_lessons_count,
                    "completion_rate": metrics.completion_rate,
                    "period_days": days,
                },
                message="Lesson metrics retrieved successfully",
            )

        except Exception as e:
            logger.error(f"Error getting lesson metrics: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to get lesson metrics"
            )

    async def batch_update_order(
        self, lesson_orders: dict[int, int]
    ) -> ServiceResponse:
        """
        Update order for multiple lessons in a batch.

        Args:
            lesson_orders: Dictionary mapping lesson IDs to new order values

        Returns:
            ServiceResponse with update results
        """
        try:
            updated_count = 0

            for lesson_id, new_order in lesson_orders.items():
                result = await self.session.execute(
                    select(Lesson).where(Lesson.id == lesson_id)
                )
                lesson = result.scalar_one_or_none()

                if lesson:
                    lesson.order = new_order
                    updated_count += 1

            await self.session.commit()

            # Invalidate cache
            await self._invalidate_cache()

            return ServiceResponse(
                success=True,
                data={
                    "updated_count": updated_count,
                    "requested_updates": len(lesson_orders),
                },
                message=f"Updated order for {updated_count} lessons",
            )

        except Exception as e:
            logger.error(f"Error batch updating lesson order: {e!s}")
            await self.session.rollback()
            return ServiceResponse(
                success=False,
                error=str(e),
                message="Failed to batch update lesson order",
            )

    async def add_lesson(self, content: str, admin_id: int, order: int = 0) -> Lesson:
        """
        Add new lesson (admin-only).

        Args:
            content: Lesson text/instructions
            admin_id: Telegram ID of admin creating lesson
            order: Display order (default 0)

        Returns:
            Created Lesson model
        """
        lesson = Lesson(content=content, admin_id=admin_id, order=order)
        self.session.add(lesson)
        await self.session.commit()
        await self.session.refresh(lesson)

        # Invalidate cache
        await redis_service.delete(self.CACHE_KEY)

        return lesson

    async def edit_lesson(self, lesson_id: int, content: str) -> Optional[Lesson]:
        """
        Edit lesson content (admin-only).

        Args:
            lesson_id: ID of lesson to edit
            content: New lesson text

        Returns:
            Updated Lesson model or None if not found
        """
        result = await self.session.execute(
            select(Lesson).where(Lesson.id == lesson_id)
        )
        lesson = result.scalar_one_or_none()

        if not lesson:
            return None

        lesson.content = content
        await self.session.commit()
        await self.session.refresh(lesson)

        # Invalidate cache
        await redis_service.delete(self.CACHE_KEY)

        return lesson

    async def reorder_lesson(self, lesson_id: int, new_order: int) -> Optional[Lesson]:
        """
        Change lesson order (admin-only).

        Args:
            lesson_id: ID of lesson to reorder
            new_order: New order value

        Returns:
            Updated Lesson model or None if not found
        """
        result = await self.session.execute(
            select(Lesson).where(Lesson.id == lesson_id)
        )
        lesson = result.scalar_one_or_none()

        if not lesson:
            return None

        lesson.order = new_order
        await self.session.commit()
        await self.session.refresh(lesson)

        # Invalidate cache
        await redis_service.delete(self.CACHE_KEY)

        return lesson

    async def remove_lesson(self, lesson_id: int) -> bool:
        """
        Remove lesson (soft delete - mark as inactive).

        Args:
            lesson_id: ID of lesson to remove

        Returns:
            True if lesson was removed, False if not found
        """
        result = await self.session.execute(
            select(Lesson).where(Lesson.id == lesson_id)
        )
        lesson = result.scalar_one_or_none()

        if not lesson:
            return False

        lesson.is_active = False
        await self.session.commit()

        # Invalidate cache
        await redis_service.delete(self.CACHE_KEY)

        return True

    async def get_lesson_by_id(self, lesson_id: int) -> Optional[Lesson]:
        """
        Get lesson by ID.

        Args:
            lesson_id: ID of lesson

        Returns:
            Lesson model or None if not found
        """
        result = await self.session.execute(
            select(Lesson).where(Lesson.id == lesson_id)
        )
        return result.scalar_one_or_none()

    def _validate_lesson_input(
        self, input_data: LessonCreateInput
    ) -> dict[str, Union[bool, str]]:
        """
        Validate lesson input data.

        Args:
            input_data: Lesson creation input

        Returns:
            Dictionary with validation result
        """
        if not input_data.content or not input_data.content.strip():
            return {
                "valid": False,
                "error": "Lesson content cannot be empty",
                "field": "content",
            }

        if len(input_data.content) > 10000:
            return {
                "valid": False,
                "error": "Lesson content too long (max 10000 characters)",
                "field": "content",
            }

        if input_data.difficulty_level < 1 or input_data.difficulty_level > 10:
            return {
                "valid": False,
                "error": "Difficulty level must be between 1 and 10",
                "field": "difficulty_level",
            }

        if (
            input_data.estimated_duration is not None
            and input_data.estimated_duration < 1
        ):
            return {
                "valid": False,
                "error": "Estimated duration must be positive",
                "field": "estimated_duration",
            }

        if input_data.order < 0:
            return {
                "valid": False,
                "error": "Order cannot be negative",
                "field": "order",
            }

        return {"valid": True}

    def _build_search_cache_key(
        self, criteria: LessonSearchCriteria, limit: int, offset: int
    ) -> str:
        """
        Build cache key for search results.

        Args:
            criteria: Search criteria
            limit: Result limit
            offset: Result offset

        Returns:
            Cache key string
        """
        key_parts = [
            f"{self.CACHE_KEY_PREFIX}search",
            f"cat:{criteria.category.value if criteria.category else 'all'}",
            f"diff_min:{criteria.difficulty_min or 'any'}",
            f"diff_max:{criteria.difficulty_max or 'any'}",
            f"admin:{criteria.admin_id or 'any'}",
            f"text:{criteria.search_text or ''}",
            f"status:{criteria.status.value if criteria.status else 'any'}",
            f"limit:{limit}",
            f"offset:{offset}",
        ]
        return ":".join(key_parts)

    async def _invalidate_cache(self) -> None:
        """Invalidate all lesson-related cache entries."""
        try:
            # Main cache keys to invalidate
            cache_keys = [
                f"{self.CACHE_KEY_PREFIX}all_active",
                # Add other specific cache keys as needed
            ]

            for key in cache_keys:
                await redis_service.delete(key)

            logger.info("Lesson cache invalidated")

        except Exception as e:
            logger.error(f"Error invalidating lesson cache: {e!s}")
