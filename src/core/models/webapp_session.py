"""Webapp session and token models for Telegram Webapp Mini-Game system."""

from datetime import datetime, timedelta, timezone
from typing import Union

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.core.services.database import Base

# For Python 3.9 compatibility


# Type aliases for complex JSON field types
JSONDict = dict[str, Union[str, int, bool, float]]


class WebappToken(Base):
    """Model for storing webapp authentication tokens."""

    __tablename__ = "webapp_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    admin_id: Mapped[Union[int, None]] = mapped_column(
        Integer, nullable=True, index=True
    )
    token_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="session"
    )  # session, admin, api
    hashed_token: Mapped[str] = mapped_column(String(128), nullable=False)
    permissions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_used_at: Mapped[Union[datetime, None]] = mapped_column(DateTime, nullable=True)
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_uses: Mapped[Union[int, None]] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    session_metadata: Mapped[Union[JSONDict, None]] = mapped_column(JSON, nullable=True)

    def is_valid(self) -> bool:
        """Check if token is valid and not expired."""
        return (
            self.is_active
            and not self.is_expired()
            and (self.max_uses is None or self.usage_count < self.max_uses)
        )

    def is_expired(self) -> bool:
        """Check if token has expired."""
        expires_at_dt = self.expires_at
        if not isinstance(expires_at_dt, datetime):
            raise TypeError("expires_at must be a datetime")
        return datetime.now(timezone.utc) > expires_at_dt

    def can_use(self) -> bool:
        """Check if token can be used (within usage limits)."""
        return self.max_uses is None or self.usage_count < self.max_uses


class WebappSession(Base):
    """Model for storing webapp user sessions."""

    __tablename__ = "webapp_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    token_id: Mapped[Union[str, None]] = mapped_column(
        String(64), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=func.now()
    )
    last_activity: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=func.now()
    )
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    current_screen: Mapped[str] = mapped_column(
        String(64), nullable=False, default="home"
    )
    screen_history: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    game_state: Mapped[Union[JSONDict, None]] = mapped_column(JSON, nullable=True)
    user_preferences: Mapped[JSONDict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    temporary_data: Mapped[JSONDict] = mapped_column(JSON, nullable=False, default=dict)
    error_state: Mapped[Union[JSONDict, None]] = mapped_column(JSON, nullable=True)
    session_metadata: Mapped[JSONDict] = mapped_column(
        JSON, nullable=False, default=dict
    )

    def update_activity(self) -> None:
        """Update last activity timestamp."""
        self.last_activity = datetime.now(timezone.utc)

    def add_screen_to_history(self, screen: str) -> None:
        """Add screen to navigation history."""
        if screen not in self.screen_history:
            self.screen_history.append(screen)
        self.current_screen = screen
        self.update_activity()

    def is_expired(self, timeout_minutes: int = 30) -> bool:
        """Check if session has expired due to inactivity."""
        cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=timeout_minutes)
        last_activity_dt = self.last_activity
        if not isinstance(last_activity_dt, datetime):
            raise TypeError("last_activity must be a datetime")
        return last_activity_dt < cutoff_time


class WebappP2PRoom(Base):
    """Model for P2P multiplayer game rooms."""

    __tablename__ = "webapp_p2p_rooms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=func.now()
    )
    max_players: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    current_players: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list
    )
    game_type: Mapped[str] = mapped_column(String(64), nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_hash: Mapped[Union[str, None]] = mapped_column(String(128), nullable=True)
    game_state: Mapped[Union[JSONDict, None]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    session_metadata: Mapped[Union[JSONDict, None]] = mapped_column(JSON, nullable=True)

    def add_player(self, user_id: int) -> bool:
        """Add a player to the room."""
        if (
            len(self.current_players) >= self.max_players
            or user_id in self.current_players
        ):
            return False
        self.current_players.append(user_id)
        return True

    def remove_player(self, user_id: int) -> bool:
        """Remove a player from the room."""
        if user_id in self.current_players:
            self.current_players.remove(user_id)
            return True
        return False

    def is_full(self) -> bool:
        """Check if room is full."""
        current_players_list = self.current_players
        max_players_int = self.max_players
        if not isinstance(current_players_list, list) or not isinstance(
            max_players_int, int
        ):
            raise TypeError("Invalid field types for is_full check")
        return len(current_players_list) >= max_players_int

    def is_empty(self) -> bool:
        """Check if room is empty."""
        return len(self.current_players) == 0
