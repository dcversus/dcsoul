"""
Comprehensive Admin Service.

This service provides centralized business logic for all admin operations
with proper type safety, validation, security, and audit logging.
"""

import logging
import os
from datetime import datetime
from typing import Any, Optional, Union, cast

from src.core.types.admin_types import (
    AdminCommandRequest,
    AdminConfig,
    AdminInfoResponse,
    AdminStatusResponse,
    LessonResponse,
    LessonsListResponse,
    SecurityContext,
    ValidationResult,
)
from src.infrastructure.database.service import AsyncSessionLocal

logger = logging.getLogger(__name__)


class AdminService:
    """Centralized admin service with comprehensive business logic."""

    def __init__(self) -> None:
        """Initialize admin service with configuration."""
        self._config: Optional[AdminConfig] = None
        self._initialize_config()

    def _initialize_config(self) -> None:
        """Initialize admin configuration from environment."""
        admin_ids_str = os.getenv("ADMIN_IDS", "").strip()
        admin_ids = (
            [int(id.strip()) for id in admin_ids_str.split(",") if id.strip()]
            if admin_ids_str
            else []
        )

        super_admin_ids_str = os.getenv("SUPER_ADMIN_IDS", "").strip()
        super_admin_ids = (
            [int(id.strip()) for id in super_admin_ids_str.split(",") if id.strip()]
            if super_admin_ids_str
            else admin_ids[:1]
        )  # First admin is super admin by default

        self._config = AdminConfig(
            admin_ids=admin_ids,
            super_admin_ids=super_admin_ids,
            default_permissions=["read", "write", "admin"],
            session_timeout_minutes=60,
            max_tokens_per_admin=5,
            audit_logging_enabled=True,
            rate_limiting_enabled=True,
        )

    @property
    def config(self) -> AdminConfig:
        """Get admin configuration."""
        if not self._config:
            raise RuntimeError("Admin service not properly initialized")
        return self._config

    async def create_security_context(
        self,
        user_id: int,
        username: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> SecurityContext:
        """Create security context for admin operations."""
        is_admin = user_id in self.config.admin_ids
        is_super_admin = user_id in self.config.super_admin_ids

        # Determine permissions based on admin level
        permissions: list[str] = []
        if is_super_admin:
            permissions = ["read", "write", "delete", "admin", "super"]
        elif is_admin:
            permissions = self.config.default_permissions

        return SecurityContext(
            user_id=user_id,
            username=username,
            permissions=permissions,
            is_admin=is_admin,
            is_super_admin=is_super_admin,
            session_id=None,  # Could be implemented later
            ip_address=ip_address,
            user_agent=user_agent,
        )

    async def validate_admin_command(
        self, command_data: AdminCommandRequest, security_context: SecurityContext
    ) -> ValidationResult:
        """Validate admin command request."""
        errors: list[str] = []
        warnings: list[str] = []

        # Check admin permissions
        if not security_context.is_admin:
            errors.append("Access denied: User is not an administrator")
            return ValidationResult(
                is_valid=False,
                errors=errors,
                warnings=warnings,
                sanitized_data=None,
            )

        # Validate specific command types
        if command_data.get("command", "").startswith("/admin_"):
            # Admin status/info commands only require admin access
            pass
        elif command_data.get("command") in [
            "/view_lessons",
            "/add_lesson",
            "/edit_lesson",
            "/remove_lesson",
            "/reorder_lesson",
        ]:
            # Lesson management commands
            if (
                command_data.get("command") != "/view_lessons"
                and "write" not in security_context.permissions
            ):
                errors.append(
                    "Access denied: Write permission required for lesson management"
                )

            # Validate lesson ID for edit/remove/reorder operations
            if command_data.get("command") in [
                "/edit_lesson",
                "/remove_lesson",
                "/reorder_lesson",
            ]:
                lesson_id = command_data.get("lesson_id")
                if (
                    lesson_id is None
                    or not isinstance(lesson_id, int)
                    or lesson_id <= 0
                ):
                    errors.append("Invalid lesson ID: Must be a positive integer")

            # Validate content for add/edit operations
            if command_data.get("command") in ["/add_lesson", "/edit_lesson"]:
                content = (command_data.get("content") or "").strip()
                if not content:
                    errors.append("Lesson content cannot be empty")
                elif len(content) > 2000:
                    warnings.append(
                        "Lesson content is very long (over 2000 characters)"
                    )

            # Validate order for reorder operation
            if command_data.get("command") == "/reorder_lesson":
                new_order = command_data.get("new_order")
                if new_order is None or not isinstance(new_order, int) or new_order < 0:
                    errors.append("Invalid order: Must be a non-negative integer")

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized_data=cast("dict[str, Any]", command_data),
        )

    async def get_system_status(
        self, security_context: SecurityContext
    ) -> AdminStatusResponse:
        """Get comprehensive system status."""
        if not security_context.is_admin:
            raise PermissionError("Admin access required")

        try:
            # Import services only when needed to avoid circular imports
            from src.observability.metrics.service import get_metrics_service

            from src.core.services.world_service import get_world_service
            from src.memory.search.rag_service import get_rag_service
            # from src.users.friendship.service import get_friend_service  # Temp. disabled

            # Get metrics
            metrics_service = await get_metrics_service()
            metrics = metrics_service.get_metrics_summary()

            # Get service health
            rag_service = await get_rag_service()
            rag_health = await rag_service.health_check()

            world_service = get_world_service()
            world_health = await world_service.health_check()

            # friend_service = get_friend_service()  # Temporarily disabled
            # friend_health = await friend_service.health_check()
            friend_health = {"status": "disabled"}  # Temporary placeholder

            return AdminStatusResponse(
                success=True,
                timestamp=datetime.utcnow(),
                bot_status="Online",
                requester=security_context.username,
                uptime_seconds=float(metrics.get("uptime_seconds", 0.0)),
                messages_total=int(metrics.get("messages_total", 0)),
                commands_total=int(metrics.get("commands_total", 0)),
                errors_total=int(metrics.get("errors_total", 0)),
                active_users_1h=int(metrics.get("active_users_1h", 0)),
                rag_service_status=str(rag_health.get("status", "unknown")),
                world_service_status=str(world_health.get("status", "unknown")),
                friend_service_status=str(friend_health.get("status", "unknown")),
                rag_documents_count=rag_health.get("document_count")
                if rag_health.get("collection_exists")
                else None,
                worlds_generated=cast(
                    "Union[int, None]", world_health.get("worlds_count")
                ),
                pending_friend_requests=cast(
                    "Union[int, None]", friend_health.get("pending_requests")
                ),
            )

        except Exception as e:
            logger.error(f"Error getting system status: {e}")
            return AdminStatusResponse(
                success=False,
                timestamp=datetime.utcnow(),
                bot_status="Error",
                requester=security_context.username,
                uptime_seconds=0.0,
                messages_total=0,
                commands_total=0,
                errors_total=1,
                active_users_1h=0,
                rag_service_status="unknown",
                world_service_status="unknown",
                friend_service_status="unknown",
                rag_documents_count=None,
                worlds_generated=None,
                pending_friend_requests=None,
            )

    async def get_system_info(
        self, security_context: SecurityContext
    ) -> AdminInfoResponse:
        """Get detailed system information."""
        if not security_context.is_admin:
            raise PermissionError("Admin access required")

        try:
            import psutil

            # System stats
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("/")

            return AdminInfoResponse(
                success=True,
                timestamp=datetime.utcnow(),
                cpu_usage_percent=float(cpu_percent),
                memory_usage_percent=float(memory.percent),
                memory_used_mb=memory.used // 1024 // 1024,
                memory_total_mb=memory.total // 1024 // 1024,
                disk_usage_percent=float(disk.percent),
                disk_used_gb=disk.used // 1024 // 1024 // 1024,
                disk_total_gb=disk.total // 1024 // 1024 // 1024,
                admins_configured=len(self.config.admin_ids),
                current_time=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            )

        except Exception as e:
            logger.error(f"Error getting system info: {e}")
            raise

    async def get_lessons(
        self, security_context: SecurityContext
    ) -> LessonsListResponse:
        """Get all lessons for admin view."""
        if not security_context.is_admin:
            raise PermissionError("Admin access required")

        try:
            from src.core.services.lesson_service import LessonService

            async with AsyncSessionLocal() as session:
                lesson_service = LessonService(session)
                lessons = await lesson_service.get_all_with_ids()

                lessons_data: list[dict[str, Any]] = []
                for lesson in lessons:
                    lesson_data = {
                        "id": lesson.id,
                        "content": lesson.content,
                        "order": lesson.order,
                        "created_at": lesson.created_at.isoformat()
                        if lesson.created_at
                        else None,
                        "updated_at": lesson.updated_at.isoformat()
                        if lesson.updated_at
                        else None,
                    }
                    lessons_data.append(lesson_data)

                return LessonsListResponse(
                    success=True,
                    lessons_count=len(lessons_data),
                    lessons=lessons_data,
                    timestamp=datetime.utcnow(),
                    total_pages=None,
                    current_page=None,
                    error_details=None,
                )

        except Exception as e:
            logger.error(f"Error getting lessons: {e}")
            raise

    async def add_lesson(
        self,
        content: str,
        security_context: SecurityContext,
        order: Optional[int] = None,
    ) -> LessonResponse:
        """Add new lesson."""
        if (
            not security_context.get("is_admin", False)
            or "write" not in security_context.permissions
        ):
            raise PermissionError("Admin write access required")

        try:
            from src.core.services.lesson_service import LessonService

            async with AsyncSessionLocal() as session:
                lesson_service = LessonService(session)
                lesson = await lesson_service.add_lesson(
                    content, security_context.user_id, order
                )

                return LessonResponse(
                    success=True,
                    message=f"Lesson #{lesson.id} added successfully",
                    lesson_id=lesson.id,
                    lesson_data={
                        "id": lesson.id,
                        "content": lesson.content,
                        "order": lesson.order,
                    },
                    timestamp=datetime.utcnow(),
                    error_details=None,
                )

        except Exception as e:
            logger.error(f"Error adding lesson: {e}")
            return LessonResponse(
                success=False,
                message=f"Failed to add lesson: {e!s}",
                lesson_id=None,
                lesson_data=None,
                timestamp=datetime.utcnow(),
                error_details={"error": str(e)},
            )

    async def edit_lesson(
        self, lesson_id: int, content: str, security_context: SecurityContext
    ) -> LessonResponse:
        """Edit existing lesson."""
        if (
            not security_context.get("is_admin", False)
            or "write" not in security_context.permissions
        ):
            raise PermissionError("Admin write access required")

        try:
            from src.core.services.lesson_service import LessonService

            async with AsyncSessionLocal() as session:
                lesson_service = LessonService(session)
                lesson = await lesson_service.edit_lesson(lesson_id, content)

                if not lesson:
                    return LessonResponse(
                        success=False,
                        message=f"Lesson #{lesson_id} not found",
                        lesson_id=lesson_id,
                        lesson_data=None,
                        timestamp=datetime.utcnow(),
                        error_details={"error": "Lesson not found"},
                    )

                return LessonResponse(
                    success=True,
                    message=f"Lesson #{lesson_id} updated successfully",
                    lesson_id=lesson.id,
                    lesson_data={
                        "id": lesson.id,
                        "content": lesson.content,
                        "order": lesson.order,
                    },
                    timestamp=datetime.utcnow(),
                    error_details=None,
                )

        except Exception as e:
            logger.error(f"Error editing lesson {lesson_id}: {e}")
            return LessonResponse(
                success=False,
                message=f"Failed to edit lesson: {e!s}",
                lesson_id=lesson_id,
                lesson_data=None,
                timestamp=datetime.utcnow(),
                error_details={"error": str(e)},
            )

    async def remove_lesson(
        self, lesson_id: int, security_context: SecurityContext
    ) -> LessonResponse:
        """Remove lesson."""
        if (
            not security_context.get("is_admin", False)
            or "write" not in security_context.permissions
        ):
            raise PermissionError("Admin write access required")

        try:
            from src.core.services.lesson_service import LessonService

            async with AsyncSessionLocal() as session:
                lesson_service = LessonService(session)
                success = await lesson_service.remove_lesson(lesson_id)

                if not success:
                    return LessonResponse(
                        success=False,
                        message=f"Lesson #{lesson_id} not found",
                        lesson_id=lesson_id,
                        lesson_data=None,
                        timestamp=datetime.utcnow(),
                        error_details={"error": "Lesson not found"},
                    )

                return LessonResponse(
                    success=True,
                    message=f"Lesson #{lesson_id} removed successfully",
                    lesson_id=lesson_id,
                    lesson_data=None,
                    timestamp=datetime.utcnow(),
                    error_details=None,
                )

        except Exception as e:
            logger.error(f"Error removing lesson {lesson_id}: {e}")
            return LessonResponse(
                success=False,
                message=f"Failed to remove lesson: {e!s}",
                lesson_id=lesson_id,
                lesson_data=None,
                timestamp=datetime.utcnow(),
                error_details={"error": str(e)},
            )

    async def reorder_lesson(
        self, lesson_id: int, new_order: int, security_context: SecurityContext
    ) -> LessonResponse:
        """Reorder lesson."""
        if (
            not security_context.get("is_admin", False)
            or "write" not in security_context.permissions
        ):
            raise PermissionError("Admin write access required")

        try:
            from src.core.services.lesson_service import LessonService

            async with AsyncSessionLocal() as session:
                lesson_service = LessonService(session)
                lesson = await lesson_service.reorder_lesson(lesson_id, new_order)

                if not lesson:
                    return LessonResponse(
                        success=False,
                        message=f"Lesson #{lesson_id} not found",
                        lesson_id=lesson_id,
                        lesson_data=None,
                        timestamp=datetime.utcnow(),
                        error_details={"error": "Lesson not found"},
                    )

                return LessonResponse(
                    success=True,
                    message=(
                        f"Lesson #{lesson_id} reordered to position "
                        f"{new_order} successfully"
                    ),
                    lesson_id=lesson.id,
                    lesson_data={
                        "id": lesson.id,
                        "content": lesson.content,
                        "order": lesson.order,
                    },
                    timestamp=datetime.utcnow(),
                    error_details=None,
                )

        except Exception as e:
            logger.error(f"Error reordering lesson {lesson_id}: {e}")
            return LessonResponse(
                success=False,
                message=f"Failed to reorder lesson: {e!s}",
                lesson_id=lesson_id,
                lesson_data=None,
                timestamp=datetime.utcnow(),
                error_details={"error": str(e)},
            )

    async def log_admin_action(
        self,
        security_context: SecurityContext,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> None:
        """Log admin action for audit purposes."""
        if not self.config.audit_logging_enabled:
            return

        try:
            # This could be extended to write to database or external logging service
            audit_data = {
                "admin_id": security_context.user_id,
                "admin_username": security_context.username,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "details": details or {},
                "timestamp": datetime.utcnow().isoformat(),
                "ip_address": security_context.ip_address,
                "user_agent": security_context.user_agent,
            }

            logger.info(f"Admin action: {audit_data}")

        except Exception as e:
            logger.error(f"Error logging admin action: {e}")


# Global admin service instance
_admin_service: Optional[AdminService] = None


async def get_admin_service() -> AdminService:
    """Get the global admin service instance."""
    global _admin_service
    if _admin_service is None:
        _admin_service = AdminService()
    return _admin_service
