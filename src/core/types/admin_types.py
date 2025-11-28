"""Type definitions for admin functionality."""

from datetime import datetime
from typing import Any, Optional, TypedDict


class AdminConfig(TypedDict):
    """Admin configuration."""

    admin_ids: list[int]
    super_admin_ids: list[int]
    default_permissions: list[str]
    session_timeout_minutes: int
    max_tokens_per_admin: int
    audit_logging_enabled: bool
    rate_limiting_enabled: bool


class SecurityContext(TypedDict, total=False):
    """Security context for admin operations."""

    user_id: int
    username: str
    permissions: list[str]
    is_admin: bool
    is_super_admin: bool
    session_id: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]


class AdminCommandRequest(TypedDict, total=False):
    """Admin command request data."""

    command: str
    lesson_id: Optional[int]
    content: Optional[str]
    new_order: Optional[int]


class ValidationResult(TypedDict):
    """Validation result for admin commands."""

    is_valid: bool
    errors: list[str]
    warnings: list[str]
    sanitized_data: Optional[dict[str, Any]]


class AdminStatusResponse(TypedDict, total=False):
    """Admin system status response."""

    success: bool
    timestamp: datetime
    bot_status: str
    requester: str
    uptime_seconds: float
    messages_total: int
    commands_total: int
    errors_total: int
    active_users_1h: int
    rag_service_status: str
    world_service_status: str
    friend_service_status: str
    rag_documents_count: Optional[int]
    worlds_generated: Optional[int]
    pending_friend_requests: Optional[int]


class AdminInfoResponse(TypedDict):
    """Admin system information response."""

    success: bool
    timestamp: datetime
    cpu_usage_percent: float
    memory_usage_percent: float
    memory_used_mb: int
    memory_total_mb: int
    disk_usage_percent: float
    disk_used_gb: int
    disk_total_gb: int
    admins_configured: int
    current_time: str


class LessonResponse(TypedDict, total=False):
    """Lesson operation response."""

    success: bool
    message: str
    lesson_id: Optional[int]
    lesson_data: Optional[dict[str, Any]]
    timestamp: datetime
    error_details: Optional[dict[str, Any]]


class LessonsListResponse(TypedDict, total=False):
    """Lessons list response."""

    success: bool
    lessons_count: int
    lessons: list[dict[str, Any]]
    timestamp: datetime
    total_pages: Optional[int]
    current_page: Optional[int]
    error_details: Optional[dict[str, Any]]


class AddLessonCommand(TypedDict, total=False):
    """Command data for adding a lesson."""

    content: str
    order: Optional[int]
    created_by: int


class EditLessonCommand(TypedDict):
    """Command data for editing a lesson."""

    lesson_id: int
    content: str
    updated_by: int


class ReorderLessonCommand(TypedDict):
    """Command data for reordering a lesson."""

    lesson_id: int
    new_order: int
    updated_by: int
