"""
Friend Model
============

Database model for friend relationships and social features.
Implements PRP-019 Friends System functionality.
"""

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import (
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship

from src.core.services.database import Base


class FriendshipStatus(Enum):
    """Friendship status enumeration."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    BLOCKED = "blocked"


class Friendship(Base):
    """Friend relationship model."""

    __tablename__ = "friendships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="User who initiated friendship",
    )
    friend_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="User who received friendship",
    )
    status: Column[FriendshipStatus] = Column(
        SQLEnum(FriendshipStatus),
        nullable=False,
        default=FriendshipStatus.PENDING,
        comment="pending/active/blocked",
    )
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    message = Column(
        Text, nullable=True, comment="Optional message with friend request"
    )
    blocked_reason = Column(
        Text, nullable=True, comment="Reason for blocking if status=blocked"
    )

    # Relationships - removed back_populates since User model doesn't have these relationships yet
    user = relationship("User", foreign_keys=[user_id])
    friend = relationship("User", foreign_keys=[friend_id])

    # Indexes for performance
    __table_args__ = (
        Index("idx_friendships_user_id", "user_id"),
        Index("idx_friendships_friend_id", "friend_id"),
        Index("idx_friendships_status", "status"),
        Index("idx_friendships_pair", "user_id", "friend_id", unique=True),
        Index("idx_friendships_created_at", "created_at"),
    )

    def __repr__(self):
        return (
            f"<Friendship(id={self.id}, user_id={self.user_id}, "
            f"friend_id={self.friend_id}, status={self.status})>"
        )

    def to_dict(self):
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

    id = Column(Integer, primary_key=True, autoincrement=True)
    from_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, comment="User sending request"
    )
    to_user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="User receiving request",
    )
    status = Column(
        String(20),
        nullable=False,
        default="pending",
        comment="pending/accepted/declined/ignored",
    )
    message = Column(Text, nullable=True, comment="Optional message with request")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    responded_at = Column(
        DateTime, nullable=True, comment="When request was responded to"
    )
    response_message = Column(Text, nullable=True, comment="Optional response message")

    # Indexes
    __table_args__ = (
        Index("idx_friend_requests_from", "from_user_id"),
        Index("idx_friend_requests_to", "to_user_id"),
        Index("idx_friend_requests_status", "status"),
        Index("idx_friend_requests_created_at", "created_at"),
    )

    def __repr__(self):
        return (
            f"<FriendRequest(id={self.id}, from_user={self.from_user_id}, "
            f"to_user={self.to_user_id}, status={self.status})>"
        )

    def to_dict(self):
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
