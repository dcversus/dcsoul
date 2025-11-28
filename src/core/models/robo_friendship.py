"""
Robo-Friendship database models.

Models for managing friendships between DCMAIDBot instances including
rumors synchronization and account linking across platforms.
"""

from datetime import datetime
from typing import Union

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.services.database import Base
from src.core.types.robo_friendship_types import (
    AccountLinkStatus,
    FriendshipStatus,
    PlatformType,
)


class RoboFriendship(Base):
    """Model for storing robo-friendship connections between bot instances."""

    __tablename__ = "robo_friendships"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    room_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    platform: Mapped[PlatformType] = mapped_column(
        String(20), nullable=False, default=PlatformType.WEB
    )

    # Status and metadata
    status: Mapped[FriendshipStatus] = mapped_column(
        String(20), nullable=False, default=FriendshipStatus.PENDING
    )
    shared_room: Mapped[bool] = mapped_column(Boolean, default=False)

    # Content fields
    last_summary: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)
    agent_vad_reaction: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)
    block_reason: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)

    # Security fields
    signature_hash: Mapped[Union[str, None]] = mapped_column(
        String(64), nullable=True, index=True
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )
    last_sync_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)

    # Relationships
    rumors: Mapped[list["RoboFriendshipRumor"]] = relationship(
        "RoboFriendshipRumor", back_populates="friendship", cascade="all, delete-orphan"
    )

    # Indexes
    __table_args__ = (
        Index("idx_robo_friendships_status_created", "status", "created_at"),
        Index("idx_robo_friendships_platform_status", "platform", "status"),
        Index("idx_robo_friendships_last_sync", "last_sync_at"),
    )

    def __repr__(self) -> str:
        status_value = self.status.value if self.status else None
        return (
            f"<RoboFriendship(id={self.id}, name='{self.name}', "
            f"status='{status_value}')>"
        )


class RoboFriendshipRumor(Base):
    """Model for storing rumors received from robo-friends."""

    __tablename__ = "robo_friendship_rumors"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    friendship_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("robo_friendships.id"), nullable=False
    )

    # Room information
    room_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    room_name: Mapped[str] = mapped_column(String(255), nullable=False)
    platform: Mapped[PlatformType] = mapped_column(
        String(20), nullable=False, default=PlatformType.WEB
    )

    # Content fields
    last_summary: Mapped[str] = mapped_column(Text, nullable=False)
    agent_vad_reaction: Mapped[str] = mapped_column(Text, nullable=False)
    shared_room: Mapped[bool] = mapped_column(Boolean, default=False)

    # Timestamps
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    # Relationships
    friendship: Mapped["RoboFriendship"] = relationship(
        "RoboFriendship", back_populates="rumors"
    )

    # Indexes
    __table_args__ = (
        Index("idx_rumors_friendship_timestamp", "friendship_id", "timestamp"),
        Index("idx_rumors_room_platform", "room_id", "platform"),
    )

    def __repr__(self) -> str:
        platform_value = self.platform.value if self.platform else None
        return (
            f"<RoboFriendshipRumor(id={self.id}, room_id='{self.room_id}', "
            f"platform='{platform_value}')>"
        )


class AccountLinkRequest(Base):
    """Model for managing account linking requests across platforms."""

    __tablename__ = "account_link_requests"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)

    # Platform information
    source_platform: Mapped[PlatformType] = mapped_column(String(20), nullable=False)
    target_platform: Mapped[PlatformType] = mapped_column(String(20), nullable=False)
    target_user_id: Mapped[Union[int, None]] = mapped_column(BigInteger, nullable=True)

    # Security fields
    pin_code: Mapped[str] = mapped_column(
        String(10), nullable=False, unique=True, index=True
    )

    # Status
    status: Mapped[AccountLinkStatus] = mapped_column(
        String(20), nullable=False, default=AccountLinkStatus.PENDING
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    confirmed_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)

    # Indexes
    __table_args__ = (
        Index("idx_account_link_user_status", "user_id", "status"),
        Index("idx_account_link_pin_status", "pin_code", "status"),
        Index("idx_account_link_expires", "expires_at"),
    )

    def __repr__(self) -> str:
        status_value = self.status.value if self.status else None
        return (
            f"<AccountLinkRequest(id={self.id}, user_id={self.user_id}, "
            f"status='{status_value}')>"
        )


class LinkedAccount(Base):
    """Model for storing linked user accounts across platforms."""

    __tablename__ = "linked_accounts"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)

    # Platform information
    platform: Mapped[PlatformType] = mapped_column(String(20), nullable=False)
    platform_user_id: Mapped[str] = mapped_column(String(255), nullable=False)

    # Status
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Metadata
    link_request_id: Mapped[Union[int, None]] = mapped_column(
        Integer, ForeignKey("account_link_requests.id"), nullable=True
    )

    # Timestamps
    linked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )
    last_used_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)

    # Relationships
    link_request: Mapped[Union["AccountLinkRequest", None]] = relationship(
        "AccountLinkRequest"
    )

    # Constraints
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "platform",
            "platform_user_id",
            name="uq_linked_account_user_platform",
        ),
        Index("idx_linked_accounts_platform_user", "platform", "platform_user_id"),
        Index("idx_linked_accounts_primary", "user_id", "is_primary"),
        Index("idx_linked_accounts_active", "user_id", "is_active"),
    )

    def __repr__(self) -> str:
        platform_value = self.platform.value if self.platform else None
        return (
            f"<LinkedAccount(id={self.id}, user_id={self.user_id}, "
            f"platform='{platform_value}')>"
        )


class RoboFriendshipEvent(Base):
    """Model for logging robo-friendship events."""

    __tablename__ = "robo_friendship_events"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    friendship_id: Mapped[Union[int, None]] = mapped_column(
        Integer, ForeignKey("robo_friendships.id"), nullable=True
    )

    # Event information
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    source_url: Mapped[Union[str, None]] = mapped_column(String(500), nullable=True)

    # Payload
    payload: Mapped[str] = mapped_column(Text, nullable=False)  # JSON string

    # Status
    processed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_message: Mapped[Union[str, None]] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    processed_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)

    # Relationships
    friendship: Mapped[Union["RoboFriendship", None]] = relationship("RoboFriendship")

    # Indexes
    __table_args__ = (
        Index("idx_events_type_created", "event_type", "created_at"),
        Index("idx_events_processed", "processed", "created_at"),
        Index("idx_events_friendship_type", "friendship_id", "event_type"),
    )

    def __repr__(self) -> str:
        return (
            f"<RoboFriendshipEvent(id={self.id}, type='{self.event_type}', "
            f"processed={self.processed})>"
        )


class RoboFriendshipStats(Base):
    """Model for storing robo-friendship statistics."""

    __tablename__ = "robo_friendship_stats"

    # Primary fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Statistics
    total_friends: Mapped[int] = mapped_column(Integer, default=0)
    active_friends: Mapped[int] = mapped_column(Integer, default=0)
    blocked_friends: Mapped[int] = mapped_column(Integer, default=0)
    pending_friends: Mapped[int] = mapped_column(Integer, default=0)

    total_rumors: Mapped[int] = mapped_column(Integer, default=0)
    processed_events: Mapped[int] = mapped_column(Integer, default=0)
    failed_events: Mapped[int] = mapped_column(Integer, default=0)

    # Timing
    last_sync_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)
    next_sync_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    def __repr__(self) -> str:
        return (
            f"<RoboFriendshipStats(id={self.id}, total_friends={self.total_friends})>"
        )
