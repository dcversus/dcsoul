"""Reminder model for scheduling and managing user reminders."""

from datetime import datetime
from enum import Enum
from typing import Union

from sqlalchemy import JSON, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.services.database import Base

# Type alias for JSON values for Python 3.9 compatibility
JSONValue = Union[str, int, float, bool, None, dict, list]


class ReminderStatus(str, Enum):
    """Reminder status enumeration."""

    ACTIVE = "active"
    TRIGGERED = "triggered"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Reminder(Base):
    """Reminder model for scheduling and managing user reminders."""

    __tablename__ = "reminders"

    # Primary fields
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    reminder_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(index=True, nullable=False)

    # Content fields
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[Union[str, None]] = mapped_column(String(255))
    description: Mapped[Union[str, None]] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Scheduling fields
    reminder_time: Mapped[datetime] = mapped_column(nullable=False, index=True)
    cron_expression: Mapped[Union[str, None]] = mapped_column(String(100))

    # Destination field (where to send the reminder)
    destination: Mapped[str] = mapped_column(String(255), nullable=False)

    # Status and tracking
    status: Mapped[ReminderStatus] = mapped_column(
        String(20), default=ReminderStatus.ACTIVE, index=True
    )
    triggered_at: Mapped[Union[datetime, None]] = mapped_column(nullable=True)
    llm_response: Mapped[Union[str, None]] = mapped_column(Text)
    delivery_result: Mapped[dict[str, JSONValue]] = mapped_column(JSON)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    def __repr__(self) -> str:
        return (
            f"<Reminder(id={self.id}, reminder_id='{self.reminder_id}', "
            f"user_id={self.user_id}, status='{self.status}')>"
        )

    def is_due(self, check_time: datetime) -> bool:
        """Check if reminder is due at the given time."""
        return self.status == ReminderStatus.ACTIVE and self.reminder_time <= check_time

    def to_dict(self) -> dict[str, JSONValue]:
        """Convert reminder to dictionary representation."""
        return {
            "id": self.id,
            "reminder_id": self.reminder_id,
            "user_id": self.user_id,
            "prompt": self.prompt,
            "title": self.title,
            "description": self.description,
            "tags": self.tags or [],
            "reminder_time": self.reminder_time.isoformat()
            if self.reminder_time
            else None,
            "cron_expression": self.cron_expression,
            "destination": self.destination,
            "status": self.status.value
            if isinstance(self.status, ReminderStatus)
            else self.status,
            "triggered_at": self.triggered_at.isoformat()
            if self.triggered_at
            else None,
            "llm_response": self.llm_response,
            "delivery_result": self.delivery_result,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
