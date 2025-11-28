"""Reminder tool for scheduling and managing reminders.

This tool provides reminder creation, listing, and deletion functionality
with cron-based scheduling and LLM-powered response generation."""

import logging
from datetime import datetime
from typing import Optional, Union

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.services.reminder_service import ReminderService
from src.core.tools.tool_executor import ToolExecutor
from src.core.types.reminder_types import (
    ReminderCheckResponse,
    ReminderListResponse,
    ReminderResponse,
)

logger = logging.getLogger(__name__)


class ReminderTool:
    """Tool interface for reminder scheduling and management."""

    def __init__(
        self, session: AsyncSession, user_id: int, tool_executor: ToolExecutor
    ) -> None:
        """Initialize reminder tool.

        Args:
            session: SQLAlchemy async session
            user_id: User ID for reminder ownership
            tool_executor: Tool executor for LLM reminder generation
        """
        self.session = session
        self.user_id = user_id
        self.reminder_service = ReminderService(session, tool_executor)

    async def create_reminder(
        self,
        prompt: str,
        reminder_time: Union[str, datetime],
        destination: str,
        title: Union[str, None] = None,
        description: Union[str, None] = None,
        tags: Optional[list] = None,
    ) -> ReminderResponse:
        """Create a new reminder."""
        return await self.reminder_service.create_reminder(
            user_id=self.user_id,
            prompt=prompt,
            reminder_time=reminder_time,
            destination=destination,
            title=title,
            description=description,
            tags=tags,
        )

    async def list_reminders(
        self,
        status: Union[str, None] = None,
        tags: Optional[list] = None,
        limit: int = 50,
        include_expired: Union[str, list, bool] = False,
    ) -> ReminderListResponse:
        """List reminders with filtering options."""
        return await self.reminder_service.list_reminders(
            user_id=self.user_id,
            status=status,
            tags=tags,
            limit=limit,
            include_expired=include_expired,
        )

    async def delete_reminder(self, reminder_id: str) -> ReminderResponse:
        """Delete a reminder."""
        return await self.reminder_service.delete_reminder(
            user_id=self.user_id, reminder_id=reminder_id
        )

    async def trigger_reminder(self, reminder_id: str) -> ReminderResponse:
        """Manually trigger a reminder and generate LLM response."""
        return await self.reminder_service.trigger_reminder(reminder_id)

    async def check_due_reminders(self) -> ReminderCheckResponse:
        """Check for due reminders and trigger them (for cron jobs)."""
        return await self.reminder_service.check_due_reminders()
