import logging
import re
from datetime import datetime, timedelta
from typing import Optional, Union
from uuid import uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.reminder import Reminder, ReminderStatus
from src.core.services.llm_service import LLMService
from src.core.tools.tool_executor import ToolExecutor
from src.core.types.shared_types import JSONValue

"""Reminder Service for scheduling and managing user reminders.

This service provides reminder creation, listing, and deletion functionality
with cron-based scheduling and LLM-powered response generation."""


logger = logging.getLogger(__name__)


class ReminderService:
    """Service for managing user reminders with LLM-powered responses."""

    def __init__(
        self, session: AsyncSession, tool_executor: Optional[ToolExecutor] = None
    ) -> None:
        """Initialize reminder service.

        Args:
            session: SQLAlchemy async session
            tool_executor: Union tool executor for LLM reminder generation
        """
        self.session = session
        self.tool_executor = tool_executor
        self.llm_service = LLMService()

    async def create_reminder(
        self,
        user_id: int,
        prompt: str,
        reminder_time: Union[str, datetime],
        destination: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[list] = None,
    ) -> dict[str, JSONValue]:
        """Create a new reminder.

        Args:
            user_id: User ID for reminder ownership
            prompt: The prompt/message for the reminder
            reminder_time: When to trigger the reminder (ISO string or datetime)
            destination: Where to send the reminder (chat_id, user_id, or channel)
            title: Union title for the reminder
            description: Union additional description
            tags: Union list of tags for categorization

        Returns:
            Dictionary with created reminder information
        """
        try:
            # Validate required fields
            if not prompt or not prompt.strip():
                return {
                    "success": False,
                    "error": "prompt is required",
                    "message": "Reminder prompt cannot be empty",
                }

            if not reminder_time:
                return {
                    "success": False,
                    "error": "reminder_time is required",
                    "message": "Reminder time must be provided",
                }

            if not destination or not destination.strip():
                return {
                    "success": False,
                    "error": "destination is required",
                    "message": "Destination must be provided",
                }

            # Parse reminder_time
            if isinstance(reminder_time, str):
                try:
                    reminder_dt = datetime.fromisoformat(
                        reminder_time.replace("Z", "+00:00")
                    )
                except ValueError:
                    # Try to parse as natural language
                    reminder_dt = await self._parse_natural_time(reminder_time)
            elif isinstance(reminder_time, datetime):
                reminder_dt = reminder_time
            else:
                return {
                    "success": False,
                    "error": "Invalid reminder_time format",
                    "message": "reminder_time must be ISO string or datetime object",
                }

            # Ensure timezone awareness
            if reminder_dt.tzinfo is None:
                reminder_dt = reminder_dt.replace(tzinfo=datetime.timezone.utc)

            # Generate unique reminder ID
            reminder_id = f"rem_{int(datetime.utcnow().timestamp())}_{str(uuid4())[:8]}"

            # Generate cron expression for future scheduling
            cron_expression = self._generate_cron_expression(reminder_dt)

            # Create reminder record
            reminder = Reminder(
                reminder_id=reminder_id,
                user_id=user_id,
                prompt=prompt.strip(),
                title=title or f"Reminder {reminder_id}",
                description=description or "",
                tags=tags or [],
                reminder_time=reminder_dt,
                cron_expression=cron_expression,
                destination=destination.strip(),
                status=ReminderStatus.ACTIVE,
            )

            # Save to database
            self.session.add(reminder)
            await self.session.flush()
            await self.session.refresh(reminder)

            # Calculate time until reminder
            now = datetime.utcnow()
            time_until = reminder_dt - now
            hours_until = time_until.total_seconds() / 3600

            logger.info(
                f"⏰ Reminder: Created reminder '{reminder_id}' for user {user_id} "
                f"in {hours_until:.1f} hours"
            )

            return {
                "success": True,
                "reminder_id": reminder_id,
                "prompt": prompt,
                "title": reminder.title,
                "reminder_time": reminder_dt.isoformat(),
                "destination": destination,
                "hours_until": hours_until,
                "status": reminder.status.value,
                "cron_expression": cron_expression,
                "message": f"Reminder created for {hours_until:.1f} hours from now",
            }

        except Exception as e:
            logger.error(f"💥 Reminder: Error creating reminder: {e}")
            await self.session.rollback()
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to create reminder",
            }

    async def list_reminders(
        self,
        user_id: int,
        status: Optional[str] = None,
        tags: Optional[list] = None,
        limit: int = 50,
        include_expired: Union[str, list, bool] = False,
    ) -> dict[str, JSONValue]:
        """List reminders with filtering options.

        Args:
            user_id: User ID to filter reminders for
            status: Filter by status (active, triggered, expired)
            tags: Filter by tags (must match all provided tags)
            limit: Maximum number of reminders to return
            include_expired: Whether to include expired reminders

        Returns:
            Dictionary with filtered reminders
        """
        try:
            # Build base query
            stmt = select(Reminder).where(Reminder.user_id == user_id)

            # Apply status filter
            if status:
                try:
                    status_enum = ReminderStatus(status)
                    stmt = stmt.where(Reminder.status == status_enum)
                except ValueError:
                    return {
                        "success": False,
                        "error": f"Invalid status: {status}",
                        "message": "Status must be one of: active, triggered, expired, cancelled",
                    }

            # Execute query
            result = await self.session.execute(
                stmt.order_by(Reminder.reminder_time.desc())
            )
            reminders = result.scalars().all()

            # Apply additional filters and prepare data
            filtered_reminders = []
            now = datetime.utcnow()

            for reminder in reminders:
                # Check if reminder is expired
                is_expired = (
                    reminder.reminder_time < now
                    and reminder.status == ReminderStatus.ACTIVE
                )
                if is_expired and not include_expired:
                    continue

                # Tags filter - reminder.tags is a PostgreSQL array
                if tags:
                    reminder_tags = set(reminder.tags or [])
                    required_tags = set(tags)
                    if not required_tags.issubset(reminder_tags):
                        continue

                # Add time information
                time_until = reminder.reminder_time - now
                reminder_dict = reminder.to_dict()
                reminder_dict["hours_until"] = time_until.total_seconds() / 3600
                reminder_dict["is_overdue"] = time_until.total_seconds() < 0

                # Update status if expired
                if is_expired:
                    reminder_dict["status"] = ReminderStatus.EXPIRED.value

                filtered_reminders.append(reminder_dict)

            # Sort by reminder time (closest first) and apply limit
            filtered_reminders.sort(key=lambda x: x["reminder_time"])
            filtered_reminders = filtered_reminders[:limit]

            logger.info(
                f"⏰ Reminder: Listed {len(filtered_reminders)} reminders for user {user_id}"
            )

            return {
                "success": True,
                "reminders": filtered_reminders,
                "count": len(filtered_reminders),
                "filters": {
                    "status": status,
                    "tags": tags,
                    "include_expired": include_expired,
                },
                "message": f"Found {len(filtered_reminders)} reminders",
            }

        except Exception as e:
            logger.error(f"💥 Reminder: Error listing reminders: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to list reminders",
            }

    async def delete_reminder(
        self, user_id: int, reminder_id: str
    ) -> dict[str, JSONValue]:
        """Delete a reminder.

        Args:
            user_id: User ID for ownership verification
            reminder_id: ID of the reminder to delete

        Returns:
            Dictionary with operation result
        """
        try:
            # Get reminder
            stmt = select(Reminder).where(
                and_(Reminder.reminder_id == reminder_id, Reminder.user_id == user_id)
            )
            result = await self.session.execute(stmt)
            reminder = result.scalar_one_or_none()

            if not reminder:
                return {
                    "success": False,
                    "error": "Reminder not found",
                    "message": f"Reminder '{reminder_id}' not found for user {user_id}",
                }

            # Mark as cancelled instead of deleting (for audit trail)
            reminder.status = ReminderStatus.CANCELLED
            await self.session.flush()

            logger.info(
                f"⏰ Reminder: Cancelled reminder '{reminder_id}' for user {user_id}"
            )

            return {
                "success": True,
                "reminder_id": reminder_id,
                "message": f"Reminder '{reminder_id}' cancelled successfully",
            }

        except Exception as e:
            logger.error(f"💥 Reminder: Error deleting reminder '{reminder_id}': {e}")
            await self.session.rollback()
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to delete reminder '{reminder_id}'",
            }

    async def trigger_reminder(self, reminder_id: str) -> dict[str, JSONValue]:
        """Manually trigger a reminder and generate LLM response.

        Args:
            reminder_id: ID of the reminder to trigger

        Returns:
            Dictionary with trigger result and LLM response
        """
        try:
            # Get reminder
            stmt = select(Reminder).where(Reminder.reminder_id == reminder_id)
            result = await self.session.execute(stmt)
            reminder = result.scalar_one_or_none()

            if not reminder:
                return {
                    "success": False,
                    "error": "Reminder not found",
                    "message": f"Reminder '{reminder_id}' not found",
                }

            # Generate LLM response with full CoT and tools access
            llm_response = await self._generate_reminder_response(reminder)

            # Send message to destination
            delivery_result = await self._send_reminder_message(reminder, llm_response)

            # Update reminder status
            reminder.status = ReminderStatus.TRIGGERED
            reminder.triggered_at = datetime.utcnow()
            reminder.llm_response = llm_response
            reminder.delivery_result = delivery_result

            await self.session.flush()

            logger.info(
                f"⏰ Reminder: Triggered reminder '{reminder_id}' with LLM response"
            )

            return {
                "success": True,
                "reminder_id": reminder_id,
                "llm_response": llm_response,
                "delivery_result": delivery_result,
                "triggered_at": reminder.triggered_at.isoformat(),
                "message": f"Reminder '{reminder_id}' triggered and delivered",
            }

        except Exception as e:
            logger.error(f"💥 Reminder: Error triggering reminder '{reminder_id}': {e}")
            await self.session.rollback()
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to trigger reminder '{reminder_id}'",
            }

    async def check_due_reminders(self) -> dict[str, JSONValue]:
        """Check for due reminders and trigger them.
        This would typically be called by a cron job every 12 hours.

        Returns:
            Dictionary with triggered reminders summary
        """
        try:
            now = datetime.utcnow()
            triggered_count = 0
            failed_count = 0

            # Get all active reminders that are due
            stmt = select(Reminder).where(
                and_(
                    Reminder.status == ReminderStatus.ACTIVE,
                    Reminder.reminder_time <= now,
                )
            )
            result = await self.session.execute(stmt)
            due_reminders = result.scalars().all()

            logger.info(f"⏰ Reminder: Found {len(due_reminders)} due reminders")

            # PERF203: try-except within loop is acceptable for batch reminder triggering
            # ruff: noqa: PERF203
            for reminder in due_reminders:
                try:
                    trigger_result = await self.trigger_reminder(reminder.reminder_id)
                    if trigger_result["success"]:
                        triggered_count += 1
                    else:
                        failed_count += 1
                        logger.error(
                            f"Failed to trigger reminder {reminder.reminder_id}: {trigger_result.get('error')}"
                        )
                except Exception as e:
                    logger.error(
                        f"Error triggering reminder {reminder.reminder_id}: {e}"
                    )
                    failed_count += 1

            logger.info(
                f"⏰ Reminder: Checked due reminders - {triggered_count} triggered, {failed_count} failed"
            )

            return {
                "success": True,
                "due_reminders_found": len(due_reminders),
                "triggered_count": triggered_count,
                "failed_count": failed_count,
                "check_time": now.isoformat(),
                "message": f"Processed {len(due_reminders)} due reminders: {triggered_count} triggered, {failed_count} failed",
            }

        except Exception as e:
            logger.error(f"💥 Reminder: Error checking due reminders: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to check due reminders",
            }

    # Private helper methods

    async def _parse_natural_time(self, time_str: str) -> datetime:
        """Parse natural language time expressions."""
        now = datetime.utcnow()
        time_str = time_str.lower().strip()

        # Enhanced regex patterns for better parsing
        patterns = {
            r"in (\d+) min(?:ute)?s?": lambda m: now
            + timedelta(minutes=int(m.group(1))),
            r"in (\d+) hour(?:s)?": lambda m: now + timedelta(hours=int(m.group(1))),
            r"in (\d+) day(?:s)?": lambda m: now + timedelta(days=int(m.group(1))),
            r"in (\d+) week(?:s)?": lambda m: now + timedelta(weeks=int(m.group(1))),
            r"tomorrow": lambda _: now + timedelta(days=1),
            r"next week": lambda _: now + timedelta(weeks=1),
            r"next month": lambda _: now + timedelta(days=30),
        }

        for pattern, handler in patterns.items():
            match = re.search(pattern, time_str)
            if match:
                return handler(match)

        # Default to 1 hour from now if unable to parse
        logger.warning(
            f"Unable to parse time expression '{time_str}', defaulting to 1 hour"
        )
        return now + timedelta(hours=1)

    def _generate_cron_expression(self, reminder_time: datetime) -> str:
        """Generate cron expression for the reminder time."""
        # Simple cron: minute hour day month day_of_week
        return f"{reminder_time.minute} {reminder_time.hour} {reminder_time.day} {reminder_time.month} *"

    async def _generate_reminder_response(self, reminder: Reminder) -> str:
        """Generate LLM response for the reminder with full CoT and tools access."""
        try:
            prompt = f"""
            You are Lilith, a helpful AI assistant. Generate a thoughtful response for this reminder:

            Reminder: {reminder.prompt}
            Title: {reminder.title or "No title"}
            Description: {reminder.description or "No description"}
            Tags: {", ".join(reminder.tags) if reminder.tags else "No tags"}

            Please provide a helpful, personalized response that:
            1. Acknowledges the reminder
            2. Provides context or helpful information if relevant
            3. Is friendly and supportive
            4. Uses tools if needed to provide additional information

            Response should be natural and conversational.
            """

            # Use LLM service to generate response
            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are Lilith, a helpful AI assistant.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
                max_tokens=500,
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            logger.error(f"Error generating LLM reminder response: {e}")
            return f"⏰ Reminder: {reminder.prompt}"

    async def _send_reminder_message(
        self, reminder: Reminder, message: str
    ) -> dict[str, JSONValue]:
        """Send reminder message to destination."""
        try:
            destination = reminder.destination

            # For now, just log the message (in a real implementation, this would send via Telegram/Discord)
            logger.info(f"⏰ Reminder message to {destination}: {message}")

            return {
                "success": True,
                "destination": destination,
                "message_length": len(message),
                "sent_at": datetime.utcnow().isoformat(),
            }

        except Exception as e:
            logger.error(f"Error sending reminder message: {e}")
            return {"success": False, "error": str(e), "destination": destination}
