"""
Friend Model
============

Database model for friend relationships and social features.
Implements PRP-019 Friends System functionality.
"""

from datetime import datetime
from enum import Enum
from typing import Union

from sqlalchemy import (
    DateTime,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import (
    Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.service import Base


class FriendshipStatus(Enum):
    """Friendship status enumeration."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    BLOCKED = "blocked"


class Friendship(Base):
    """Friend relationship model."""

    __tablename__ = "friendships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="User who initiated friendship"
    )
    friend_id: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="User who received friendship"
    )
    status: Mapped[FriendshipStatus] = mapped_column(
        SQLEnum(FriendshipStatus),
        nullable=False,
        default=FriendshipStatus.PENDING,
        comment="pending/active/blocked",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    message: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True, comment="Union message with friend request"
    )
    blocked_reason: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True, comment="Reason for blocking if status=blocked"
    )

    # Relationships
    user = relationship(
        "User", foreign_keys=[user_id], back_populates="friendships_initiated"
    )
    friend = relationship(
        "User", foreign_keys=[friend_id], back_populates="friendships_received"
    )

    # Indexes for performance
    __table_args__ = (
        Index("idx_friendships_user_id", "user_id"),
        Index("idx_friendships_friend_id", "friend_id"),
        Index("idx_friendships_status", "status"),
        Index("idx_friendships_pair", "user_id", "friend_id", unique=True),
        Index("idx_friendships_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Friendship(id={self.id}, user_id={self.user_id}, friend_id={self.friend_id}, status={self.status})>"

    def to_dict(self) -> dict:
        """Convert friendship to dictionary."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "friend_id": self.friend_id,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "message": self.message,
            "blocked_reason": self.blocked_reason,
        }

    @property
    def is_active(self) -> bool:
        """Check if friendship is active."""
        # Convert to enum value for comparison
        current_status = self.status
        if hasattr(current_status, "value"):
            return current_status.value == FriendshipStatus.ACCEPTED.value
        return False

    @property
    def is_pending(self) -> bool:
        """Check if friendship is pending."""
        # Convert to enum value for comparison
        current_status = self.status
        if hasattr(current_status, "value"):
            return current_status.value == FriendshipStatus.PENDING.value
        return False

    @property
    def is_blocked(self) -> bool:
        """Check if friendship is blocked."""
        # Convert to enum value for comparison
        current_status = self.status
        if hasattr(current_status, "value"):
            return current_status.value == FriendshipStatus.BLOCKED.value
        return False


class FriendRequest(Base):
    """Friend request model for detailed tracking."""

    __tablename__ = "friend_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_user_id: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="User sending request"
    )
    to_user_id: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="User receiving request"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="pending/accepted/declined/ignored",
    )
    message: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True, comment="Union message with request"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    responded_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime, nullable=True, comment="When request was responded to"
    )
    response_message: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True, comment="Union response message"
    )

    # Indexes
    __table_args__ = (
        Index("idx_friend_requests_from", "from_user_id"),
        Index("idx_friend_requests_to", "to_user_id"),
        Index("idx_friend_requests_status", "status"),
        Index("idx_friend_requests_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<FriendRequest(id={self.id}, from_user={self.from_user_id}, to_user={self.to_user_id}, status={self.status})>"

    def to_dict(self) -> dict:
        """Convert friend request to dictionary."""
        return {
            "id": self.id,
            "from_user_id": self.from_user_id,
            "to_user_id": self.to_user_id,
            "status": self.status,
            "message": self.message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "responded_at": self.responded_at.isoformat()
            if self.responded_at
            else None,
            "response_message": self.response_message,
        }
