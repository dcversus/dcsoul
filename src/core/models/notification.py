"""Notification System Database Models
PRP-014: Smart Notification and Alert System"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional, TypedDict, Union

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from src.core.services.database import Base


class NotificationDict(TypedDict):
    """Dictionary representation of a notification."""

    id: int
    user_id: int
    type: str
    title: str
    content: str
    priority: str
    scheduled_at: Optional[str]
    sent_at: Optional[str]
    expires_at: Optional[str]
    metadata: Optional[Union[dict, list]]
    template_id: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]


# Simplified type aliases for JSON fields (avoiding JSONValue for mypy strictness)
JSONDict = dict[
    str,
    Union[
        str,
        int,
        float,
        bool,
        list,
        dict[str, str],
        list[str],
        list[Union[str, int, float]],
    ],
]
UnionNotificationMetadata = Union[JSONDict]
UnionTemplateVariables = Union[JSONDict]
UnionDeliveryResponseData = Union[JSONDict]
UnionInteractionData = Union[JSONDict]


class NotificationStatus(str, Enum):
    """Status of notifications."""

    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    CANCELLED = "cancelled"


class NotificationType(str, Enum):
    """Types of notifications."""

    SYSTEM_UPDATE = "system_update"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"
    REMINDER = "reminder"
    ACHIEVEMENT = "achievement"
    URGENT = "urgent"
    MARKETING = "marketing"
    SOCIAL = "social"


class NotificationPriority(str, Enum):
    """Notification priority levels."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class NotificationChannel(str, Enum):
    """Available notification delivery channels."""

    TELEGRAM = "telegram"
    EMAIL = "email"
    IN_APP = "in_app"
    PUSH = "push"


class DeliveryStatus(str, Enum):
    """Notification delivery status."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
    RETRYING = "retrying"
    CANCELLED = "cancelled"


class Notification(Base):
    """Main notification model for storing notification data."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationPriority.NORMAL
    )

    # Scheduling and timing
    scheduled_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sent_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Metadata
    notification_metadata: Mapped[UnionNotificationMetadata] = mapped_column(
        JSON, nullable=True
    )  # Additional notification data
    template_id: Mapped[Union[str, None]] = mapped_column(
        String(100), nullable=True
    )  # Template reference

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    delivery_logs = relationship(
        "DeliveryLog", back_populates="notification", cascade="all, delete-orphan"
    )

    # Indexes for performance
    __table_args__ = (
        Index("idx_notifications_user_status", "user_id", "created_at"),
        Index("idx_notifications_priority_scheduled", "priority", "scheduled_at"),
        Index("idx_notifications_type_created", "type", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<Notification(id={self.id}, user_id={self.user_id}, "
            f"type={self.type}, title={self.title[:50]})>"
        )

    def to_dict(self) -> NotificationDict:
        """Convert notification to dictionary."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "type": self.type,
            "title": self.title,
            "content": self.content,
            "priority": self.priority,
            "scheduled_at": self.scheduled_at.isoformat()
            if self.scheduled_at
            else None,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "metadata": self.notification_metadata or None,
            "template_id": self.template_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class NotificationTemplate(Base):
    """Template model for reusable notification content."""

    __tablename__ = "notification_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    title_template: Mapped[str] = mapped_column(String(255), nullable=False)
    content_template: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)

    # Template metadata
    variables: Mapped[UnionTemplateVariables] = mapped_column(
        JSON, nullable=True
    )  # Template variables definition
    default_priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationPriority.NORMAL
    )

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<NotificationTemplate(id={self.id}, name={self.name}, type={self.type})>"
        )


class UserNotificationPreference(Base):
    """User notification preferences and settings."""

    __tablename__ = "user_notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, unique=True, nullable=False, index=True
    )

    # Channel preferences
    enabled_channels: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=lambda: [NotificationChannel.TELEGRAM.value]
    )
    preferred_channel: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationChannel.TELEGRAM.value
    )

    # Quiet hours
    quiet_hours_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    quiet_hours_start: Mapped[Union[str, None]] = mapped_column(
        String(5), nullable=True
    )  # HH:MM format
    quiet_hours_end: Mapped[Union[str, None]] = mapped_column(
        String(5), nullable=True
    )  # HH:MM format
    timezone: Mapped[Union[str, None]] = mapped_column(
        String(50), nullable=True, default="utc"
    )

    # Frequency control
    max_notifications_per_hour: Mapped[Union[int, None]] = mapped_column(
        Integer, nullable=True, default=10
    )
    max_notifications_per_day: Mapped[Union[int, None]] = mapped_column(
        Integer, nullable=True, default=50
    )

    # Content preferences
    enabled_types: Mapped[list[str]] = mapped_column(
        JSON, nullable=True
    )  # Which notification types to receive
    language: Mapped[Union[str, None]] = mapped_column(
        String(10), nullable=True, default="en"
    )

    # Email preferences
    email_address: Mapped[Union[str, None]] = mapped_column(String(255), nullable=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<UserNotificationPreference(user_id={self.user_id}, "
            f"preferred_channel={self.preferred_channel})>"
        )

    def get_enabled_channels_list(self) -> list[NotificationChannel]:
        """Get enabled channels as list of enums."""
        if not self.enabled_channels:
            return [NotificationChannel.TELEGRAM]
        return [NotificationChannel(channel) for channel in self.enabled_channels]

    def is_channel_enabled(self, channel: NotificationChannel) -> bool:
        """Check if a specific channel is enabled."""
        return channel in self.get_enabled_channels_list()


class DeliveryLog(Base):
    """Log of notification delivery attempts and results."""

    __tablename__ = "delivery_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    notification_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("notifications.id"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)

    # Delivery attempt details
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DeliveryStatus.PENDING
    )

    # Timing
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivery_time_ms: Mapped[Union[int, None]] = mapped_column(Integer, nullable=True)

    # Results
    success: Mapped[Union[bool, None]] = mapped_column(Boolean, nullable=True)
    message_id: Mapped[Union[str, None]] = mapped_column(
        String(255), nullable=True
    )  # External service message ID
    error_message: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Union[str, None]] = mapped_column(String(100), nullable=True)

    # Response data
    response_data: Mapped[UnionDeliveryResponseData] = mapped_column(
        JSON, nullable=True
    )

    # Relationships
    notification = relationship("Notification", back_populates="delivery_logs")

    # Indexes
    __table_args__ = (
        Index("idx_delivery_logs_notification_status", "notification_id", "status"),
        Index("idx_delivery_logs_channel_status", "channel", "status"),
        Index("idx_delivery_logs_created", "started_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<DeliveryLog(id={self.id}, notification_id={self.notification_id}, "
            f"channel={self.channel}, success={self.success})>"
        )


class NotificationHistory(Base):
    """Historical record of all notifications sent to users."""

    __tablename__ = "notification_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    notification_id: Mapped[Union[int, None]] = mapped_column(
        Integer, ForeignKey("notifications.id"), nullable=True, index=True
    )

    # Notification summary
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content_preview: Mapped[str] = mapped_column(
        String(500), nullable=False
    )  # First 500 chars

    # Delivery summary
    channels_sent: Mapped[list[str]] = mapped_column(
        JSON, nullable=False
    )  # List of channels used
    first_delivery_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    final_delivery_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # User interaction
    read_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    clicked_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    interaction_data: Mapped[UnionInteractionData] = mapped_column(JSON, nullable=True)

    # Performance metrics
    total_delivery_time_ms: Mapped[Union[int, None]] = mapped_column(
        Integer, nullable=True
    )
    delivery_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Indexes
    __table_args__ = (
        Index("idx_notification_history_user_created", "user_id", "created_at"),
        Index("idx_notification_history_type_created", "type", "created_at"),
        Index(
            "idx_notification_history_interaction", "user_id", "read_at", "clicked_at"
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<NotificationHistory(id={self.id}, user_id={self.user_id}, "
            f"type={self.type})>"
        )


# Data transfer objects (for easier handling in services)
@dataclass
class NotificationData:
    """Data transfer object for creating notifications."""

    user_id: int
    type: NotificationType
    title: str
    content: str
    priority: NotificationPriority = NotificationPriority.NORMAL
    scheduled_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    notification_metadata: Optional[UnionNotificationMetadata] = None
    template_id: Optional[str] = None


@dataclass
class DeliveryResult:
    """Result of a delivery attempt."""

    success: bool
    channel: NotificationChannel
    message_id: Optional[str] = None
    delivery_time_ms: int = 0
    error: Optional[str] = None
    response_data: Optional[UnionDeliveryResponseData] = None


@dataclass
class UserNotificationPreferenceData:
    """Data transfer object for user preferences."""

    user_id: int
    enabled_channels: list[NotificationChannel]
    preferred_channel: NotificationChannel = NotificationChannel.TELEGRAM
    quiet_hours_enabled: bool = False
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    timezone: str = "utc"
    max_notifications_per_hour: Optional[int] = 10
    max_notifications_per_day: Optional[int] = 50
    enabled_types: Optional[list[NotificationType]] = None
    language: str = "en"
    email_address: Optional[str] = None
    email_enabled: bool = True
