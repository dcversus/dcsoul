import hashlib
import logging
import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.webapp_session import WebappSession as WebappSessionModel
from src.core.models.webapp_session import WebappToken as WebappTokenModel
from src.core.services.event_service import EventService
from src.core.types.shared_types import (
    IntOrNone,
    SessionID,
    StringOrNone,
    UserID,
)
from src.core.types.webapp_types import (
    WebappConfig,
    WebappTokenValidationResult,
)

# Define JSONObject locally to avoid import issues
JSONObject = dict[str, Any]

"""Webapp service for Telegram Webapp Mini-Game system.

This service provides comprehensive business logic for managing webapp
sessions, tokens, events, and game state with full type safety."""

logger = logging.getLogger(__name__)


# For Python 3.9 compatibility

# ADDITIONAL TYPE DEFINITIONS (not in webapp_types.py)
# ============================================================================

# Type aliases for webapp-specific literals using shared types
WebappStatus = Literal["healthy", "degraded", "unhealthy", "maintenance"]
TokenErrorCode = Literal[
    "invalid_format", "expired", "revoked", "not_found", "permission_denied"
]
TokenType = Literal["session", "admin", "api"]

# Type aliases for common patterns using shared types to avoid TypeAlias issues
SessionMetadataDict = dict[str, Any]
EventMetadataDict = dict[str, Any]
SystemMetricsDict = dict[str, Any]
RoomMetadataDict = dict[str, Any]


@dataclass
class TokenData:
    """Token data structure for webapp tokens."""

    token_id: str
    user_id: UserID
    token_type: TokenType
    created_at: datetime
    expires_at: datetime
    is_active: bool
    permissions: list[str]
    usage_count: int
    max_uses: IntOrNone = None


@dataclass
class SessionMetadata:
    """Session metadata structure."""

    data: SessionMetadataDict = field(default_factory=dict)


@dataclass
class EventMetadata:
    """Event metadata structure."""

    data: EventMetadataDict = field(default_factory=dict)


@dataclass
class SystemMetrics:
    """System metrics structure."""

    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class RoomMetadata:
    """Room metadata structure."""

    data: RoomMetadataDict = field(default_factory=dict)


@dataclass
class PlayerInfo:
    """Player information structure."""

    user_id: UserID
    username: str
    joined_at: str
    is_ready: bool = False


# Type alias for players list
CurrentPlayers = list[PlayerInfo]


# Event submission and validation types
@dataclass
class ExtendedWebappEventSubmissionRequest:
    """Extended event submission request with batch support."""

    token: str
    events: list[dict[str, Any]]


@dataclass
class ExtendedWebappEventSubmissionResponse:
    """Extended event submission response with batch details."""

    success: bool
    accepted_events: int
    rejected_events: int
    errors: list[str]
    batch_id: StringOrNone = None
    next_allowed_at: StringOrNone = None


@dataclass
class ExtendedWebappEvent:
    """Extended webapp event with additional metadata."""

    event_id: str
    event_type: str
    timestamp: int
    user_id: UserID
    session_id: SessionID
    data: dict[str, Any]
    event_subtype: StringOrNone = None
    metadata: Optional[EventMetadata] = None


@dataclass
class ExtendedValidatedWebappEvent:
    """Extended validated webapp event with processing metadata."""

    event: ExtendedWebappEvent
    is_valid: bool
    validation_errors: list[str]
    processing_time_ms: int
    timestamp: datetime


@dataclass
class ExtendedWebappTokenData:
    """Extended token data with additional fields."""

    token_id: str
    user_id: UserID
    admin_id: IntOrNone
    token_type: TokenType
    permissions: list[str]
    created_at: str
    expires_at: str
    last_used_at: StringOrNone
    usage_count: int
    max_uses: Optional[int]
    is_active: bool
    metadata: Optional[dict[str, Any]] = None


@dataclass
class ExtendedWebappUserData:
    """Extended user data with session information."""

    user_id: UserID
    username: str
    first_name: str
    last_name: str
    language_code: str
    is_premium: bool
    is_bot: bool
    chat_id: IntOrNone
    session_id: SessionID
    session_started_at: str
    last_activity_at: str
    events_count: int
    is_admin: bool


@dataclass
class ExtendedWebappSession:
    """Extended webapp session with metadata support."""

    session_id: SessionID
    user_id: UserID
    created_at: datetime
    last_activity: datetime
    event_count: int
    is_active: bool
    current_screen: str
    metadata: dict[str, Any]


@dataclass
class ExtendedWebappSessionState:
    """Extended webapp session state with full game data."""

    session_id: SessionID
    user_id: UserID
    current_screen: str
    screen_history: list[str]
    game_state: Optional[dict[str, Any]]
    user_preferences: dict[str, Any]
    temporary_data: dict[str, Any]
    error_state: Optional[dict[str, Union[str, int, float]]]
    last_interaction: str
    is_active: bool


@dataclass
class ExtendedWebappState:
    """Extended webapp system state with metrics."""

    config: WebappConfig
    active_sessions: dict[str, ExtendedWebappSessionState]
    event_queue: list[ExtendedWebappEvent]
    active_tokens: dict[str, ExtendedWebappTokenData]
    system_metrics: dict[str, Any]
    last_cleanup: str


@dataclass
class ExtendedWebappStatusResponse:
    """Extended webapp status response with system metrics."""

    status: WebappStatus
    version: str
    uptime_seconds: int
    active_sessions: int
    events_processed_today: int
    system_load: Optional[SystemMetrics]
    last_error: StringOrNone


@dataclass
class ExtendedWebappP2PRoomInfo:
    """Extended P2P room information with player details."""

    room_id: str
    name: str
    created_by: UserID
    created_at: str
    max_players: int
    current_players: CurrentPlayers
    game_type: str
    is_private: bool
    password_hash: StringOrNone
    metadata: Optional[RoomMetadata]


class WebappService:
    """Service for managing webapp operations with type safety."""

    def __init__(
        self, session: AsyncSession, config: Optional[WebappConfig] = None
    ) -> None:
        """Initialize webapp service with database session and configuration."""
        self.session = session
        self.config = config or self._get_default_config()
        self._event_queue: list[ExtendedWebappEvent] = []
        self._active_sessions: dict[SessionID, ExtendedWebappSession] = {}
        self.admin_ids = [
            int(id.strip())
            for id in os.getenv("ADMIN_IDS", "").split(",")
            if id.strip()
        ]

    def _get_default_config(self) -> WebappConfig:
        """Get default webapp configuration."""
        return WebappConfig(
            max_token_age_hours=24,
            allowed_event_types=[
                "button_click",
                "input_change",
                "page_load",
                "page_unload",
                "form_submit",
                "game_action",
                "error",
                "custom",
            ],
            rate_limit_per_minute=60,
            rate_limit_per_hour=1000,
            enable_admin_only=True,
            debug_mode=False,
            allowed_origins=["*"],
            session_timeout_minutes=30,
            max_events_per_session=1000,
        )

    # ============================================================================
    # TOKEN MANAGEMENT
    # ============================================================================

    async def generate_token(
        self,
        user_id: UserID,
        token_type: TokenType = "session",
        permissions: Optional[list[str]] = None,
        expires_in_hours: Optional[int] = None,
        max_uses: Optional[int] = None,
        admin_id: Optional[int] = None,
    ) -> TokenData:
        """Generate a new webapp token with type safety."""
        try:
            # Validate inputs
            if not isinstance(user_id, int) or user_id <= 0:
                raise ValueError(f"Invalid user_id: {user_id}")

            if token_type not in ["session", "admin", "api"]:
                raise ValueError(f"Invalid token_type: {token_type}")

            permissions = permissions or ["read"]
            expires_in_hours = expires_in_hours or self.config.max_token_age_hours

            # Generate token data
            token_id = secrets.token_urlsafe(32)
            raw_token = f"webapp_{token_id}_{secrets.token_hex(16)}"
            hashed_token = self._hash_token(raw_token)

            created_at = datetime.now(timezone.utc)
            expires_at = created_at + timedelta(hours=expires_in_hours)

            # Create token dataclass with validation
            token = TokenData(
                token_id=token_id,
                user_id=user_id,
                token_type=token_type,
                created_at=created_at,
                expires_at=expires_at,
                is_active=True,
                permissions=permissions,
                usage_count=0,
                max_uses=max_uses,
            )

            # Store token in database
            db_token = WebappTokenModel(
                token_id=token.token_id,
                user_id=token.user_id,
                admin_id=admin_id if admin_id else None,
                token_type=token.token_type,
                hashed_token=hashed_token,
                permissions=token.permissions,
                created_at=token.created_at,
                expires_at=token.expires_at,
                max_uses=token.max_uses,
                is_active=token.is_active,
            )

            self.session.add(db_token)
            await self.session.commit()

            logger.info(
                f"Generated {token_type} token for user {user_id} "
                f"(expires: {expires_at.isoformat()})"
            )
            return token

        except Exception as e:
            logger.error(f"Error generating token: {e}", exc_info=True)
            raise

    async def validate_token(
        self, raw_token: str, required_permission: StringOrNone = None
    ) -> WebappTokenValidationResult:
        """Validate a webapp token with comprehensive checks."""
        try:
            # Extract token_id from raw token
            if not raw_token.startswith("webapp_"):
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message="Invalid token format",
                )

            # Split and extract token_id
            parts = raw_token.split("_", 2)
            if len(parts) < 3:
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message="Malformed token",
                )

            token_id = parts[1]

            # Check if token exists in database
            stmt = select(WebappTokenModel).where(WebappTokenModel.token_id == token_id)
            result = await self.session.execute(stmt)
            db_token = result.scalar_one_or_none()

            if not db_token:
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message="Token not found",
                )

            # Validate token
            current_time = datetime.now(timezone.utc)
            is_expired = current_time > db_token.expires_at
            is_revoked = not db_token.is_active

            if is_expired or is_revoked:
                error_message = (
                    "Token expired"
                    if is_expired
                    else "Token revoked"
                    if is_revoked
                    else "Token invalid"
                )
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message=error_message,
                )

            # Check permissions
            token_permissions = db_token.permissions or []
            if required_permission and required_permission not in token_permissions:
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message=f"Permission '{required_permission}' required",
                )

            # Get user data (check if user is admin)
            user_data = await self._get_user_data(db_token.user_id)
            if not user_data:
                return WebappTokenValidationResult(
                    is_valid=False,
                    user_id=None,
                    session_id=None,
                    expires_at=None,
                    error_message="User not found",
                )

            # Update token usage in database
            db_token.usage_count += 1
            db_token.last_used_at = current_time
            await self.session.commit()

            logger.info(f"Token validated successfully for user {db_token.user_id}")
            return WebappTokenValidationResult(
                is_valid=True,
                user_id=db_token.user_id,
                session_id=user_data.session_id,
                expires_at=db_token.expires_at,
                error_message=None,
            )

        except Exception as e:
            logger.error(f"Error validating token: {e}", exc_info=True)
            return WebappTokenValidationResult(
                is_valid=False,
                user_id=None,
                session_id=None,
                expires_at=None,
                error_message="Internal validation error",
            )

    def _hash_token(self, token: str) -> str:
        """Hash a token for secure storage."""
        return hashlib.sha256(token.encode()).hexdigest()

    async def _get_user_data(self, user_id: UserID) -> ExtendedWebappUserData:
        """Get user data from database or cache."""
        # Check if user is admin based on ADMIN_IDS environment variable
        is_admin = user_id in self.admin_ids

        return ExtendedWebappUserData(
            user_id=user_id,
            username=f"user_{user_id}",
            first_name="Admin" if is_admin else "User",
            last_name=f"#{user_id}",
            language_code="en",
            is_premium=is_admin,
            is_bot=False,
            chat_id=None,
            session_id="",
            session_started_at=datetime.now(timezone.utc).isoformat(),
            last_activity_at=datetime.now(timezone.utc).isoformat(),
            events_count=0,
            is_admin=is_admin,
        )

    # ============================================================================
    # SESSION MANAGEMENT
    # ============================================================================

    async def create_session(
        self,
        user_id: UserID,
        session_id: SessionID,
        initial_screen: str = "home",
        metadata: Optional[SessionMetadataDict] = None,
    ) -> ExtendedWebappSession:
        """Create a new webapp session with validation."""
        try:
            # Validate inputs
            if not isinstance(user_id, int) or user_id <= 0:
                raise ValueError(f"Invalid user_id: {user_id}")

            if not session_id or not isinstance(session_id, str):
                raise ValueError("Session ID must be a non-empty string")

            # Check if session already exists in database
            stmt = select(WebappSessionModel).where(
                WebappSessionModel.session_id == session_id
            )
            result = await self.session.execute(stmt)
            existing_session = result.scalar_one_or_none()

            if existing_session:
                logger.warning(
                    f"Session {session_id} already exists, returning existing"
                )
                # Convert database metadata to proper type
                session_metadata: SessionMetadataDict = {}
                if existing_session.session_metadata:
                    session_metadata = dict(existing_session.session_metadata)

                return ExtendedWebappSession(
                    session_id=existing_session.session_id,
                    user_id=existing_session.user_id,
                    created_at=existing_session.created_at,
                    last_activity=existing_session.last_activity,
                    event_count=existing_session.event_count,
                    is_active=existing_session.is_active,
                    current_screen=existing_session.current_screen,
                    metadata=session_metadata,
                )

            # Create session in database
            db_session_model = WebappSessionModel(
                session_id=session_id,
                user_id=user_id,
                created_at=datetime.now(timezone.utc),
                last_activity=datetime.now(timezone.utc),
                event_count=0,
                is_active=True,
                current_screen=initial_screen,
                session_metadata=metadata if metadata is not None else {},
            )

            self.session.add(db_session_model)
            await self.session.commit()

            # Convert database metadata to proper type
            db_metadata: SessionMetadataDict = {}
            if db_session_model.session_metadata:
                db_metadata = dict(db_session_model.session_metadata)

            session = ExtendedWebappSession(
                session_id=db_session_model.session_id,
                user_id=db_session_model.user_id,
                created_at=db_session_model.created_at,
                last_activity=db_session_model.last_activity,
                event_count=db_session_model.event_count,
                is_active=db_session_model.is_active,
                current_screen=db_session_model.current_screen,
                metadata=db_metadata,
            )

            # Also store in active sessions cache
            self._active_sessions[session_id] = session

            logger.info(f"Created session {session_id} for user {user_id}")
            return session

        except Exception as e:
            logger.error(f"Error creating session: {e}", exc_info=True)
            raise

    async def get_session(
        self, session_id: SessionID
    ) -> Optional[ExtendedWebappSession]:
        """Get an active session by ID."""
        try:
            stmt = select(WebappSessionModel).where(
                WebappSessionModel.session_id == session_id,
                WebappSessionModel.is_active,
            )
            result = await self.session.execute(stmt)
            db_session = result.scalar_one_or_none()

            if not db_session:
                return None

            # Convert database metadata to proper type
            session_metadata: SessionMetadataDict = {}
            if db_session.session_metadata:
                session_metadata = dict(db_session.session_metadata)

            return ExtendedWebappSession(
                session_id=db_session.session_id,
                user_id=db_session.user_id,
                created_at=db_session.created_at,
                last_activity=db_session.last_activity,
                event_count=db_session.event_count,
                is_active=db_session.is_active,
                current_screen=db_session.current_screen,
                metadata=session_metadata,
            )

        except Exception as e:
            logger.error(f"Error getting session {session_id}: {e}", exc_info=True)
            return None

    async def update_session(
        self,
        session_id: SessionID,
        current_screen: StringOrNone = None,
        metadata: Optional[SessionMetadataDict] = None,
    ) -> bool:
        """Update an existing session."""
        try:
            session = self._active_sessions.get(session_id)
            if not session:
                return False

            if current_screen:
                session.current_screen = current_screen

            if metadata:
                session.metadata.update(metadata)

            session.last_activity = datetime.now(timezone.utc)

            logger.debug(f"Updated session {session_id}")
            return True

        except Exception as e:
            logger.error(f"Error updating session: {e}", exc_info=True)
            return False

    async def cleanup_expired_sessions(self) -> int:
        """Clean up expired sessions and return count of cleaned sessions."""
        try:
            cutoff_time = datetime.now(timezone.utc) - timedelta(
                minutes=self.config.session_timeout_minutes
            )

            expired_sessions = [
                session_id
                for session_id, session in self._active_sessions.items()
                if session.last_activity < cutoff_time
            ]

            for session_id in expired_sessions:
                del self._active_sessions[session_id]

            if expired_sessions:
                logger.info(f"Cleaned up {len(expired_sessions)} expired sessions")

            return len(expired_sessions)

        except Exception as e:
            logger.error(f"Error cleaning up sessions: {e}", exc_info=True)
            return 0

    # ============================================================================
    # EVENT MANAGEMENT
    # ============================================================================

    async def submit_events(
        self, request: ExtendedWebappEventSubmissionRequest
    ) -> ExtendedWebappEventSubmissionResponse:
        """Submit a batch of events with validation and processing."""
        try:
            # Validate token first
            token_validation = await self.validate_token(request.token)
            if not token_validation.is_valid:
                return ExtendedWebappEventSubmissionResponse(
                    success=False,
                    accepted_events=0,
                    rejected_events=len(request.events),
                    errors=[
                        token_validation.error_message or "Token validation failed"
                    ],
                    batch_id=None,
                    next_allowed_at=None,
                )

            # Process events
            accepted_events = 0
            rejected_events = 0
            errors: list[str] = []

            # PERF203: try-except within loop is acceptable for batch event processing
            # ruff: noqa: PERF203
            for event_data in request.events:
                try:
                    # Convert dict to ExtendedWebappEvent with proper type casting
                    event_id_raw = event_data.get("id", "")
                    event_type_raw = event_data.get("type", "")
                    timestamp_raw = event_data.get("timestamp", 0)
                    user_id_raw = event_data.get("user_id", 0)
                    session_id_raw = event_data.get("session_id", "")
                    data_raw = event_data.get("data", {})
                    event_subtype_raw = event_data.get("event_subtype")
                    metadata_raw = event_data.get("metadata")

                    event = ExtendedWebappEvent(
                        event_id=str(event_id_raw) if event_id_raw is not None else "",
                        event_type=str(event_type_raw)
                        if event_type_raw is not None
                        else "",
                        timestamp=int(timestamp_raw)
                        if isinstance(timestamp_raw, (int, str))
                        and str(timestamp_raw).isdigit()
                        else 0,
                        user_id=int(user_id_raw)
                        if isinstance(user_id_raw, (int, str))
                        and str(user_id_raw).isdigit()
                        else 0,
                        session_id=str(session_id_raw)
                        if session_id_raw is not None
                        else "",
                        data=dict(data_raw) if isinstance(data_raw, dict) else {},
                        event_subtype=str(event_subtype_raw)
                        if event_subtype_raw is not None
                        else None,
                        metadata=EventMetadata(data=dict(metadata_raw))
                        if isinstance(metadata_raw, dict)
                        else None,
                    )

                    # Validate event structure
                    validation_result = await self._validate_event(event)
                    if validation_result.is_valid:
                        # Store event in database via EventService
                        await self._store_event(event)
                        self._event_queue.append(event)
                        accepted_events += 1
                    else:
                        rejected_events += 1
                        errors.extend(validation_result.validation_errors)

                except Exception as e:
                    rejected_events += 1
                    error_msg = (
                        f"Error processing event {event_data.get('id', 'unknown')}: "
                        f"{e!s}"
                    )
                    errors.append(error_msg)

            # Generate batch ID if any events were accepted
            batch_id = None
            if accepted_events > 0:
                batch_id = f"batch_{secrets.token_hex(8)}"

            success = rejected_events == 0
            logger.info(
                f"Event submission: {accepted_events} accepted, "
                f"{rejected_events} rejected"
            )

            return ExtendedWebappEventSubmissionResponse(
                success=success,
                accepted_events=accepted_events,
                rejected_events=rejected_events,
                errors=errors,
                batch_id=batch_id,
                next_allowed_at=None,
            )

        except Exception as e:
            logger.error(f"Error submitting events: {e}", exc_info=True)
            return ExtendedWebappEventSubmissionResponse(
                success=False,
                accepted_events=0,
                rejected_events=len(request.events),
                errors=[f"Internal error: {e!s}"],
                batch_id=None,
                next_allowed_at=None,
            )

    async def _validate_event(
        self, event: ExtendedWebappEvent
    ) -> ExtendedValidatedWebappEvent:
        """Validate a single webapp event."""
        validation_errors: list[str] = []
        start_time = datetime.now(timezone.utc)

        # Check required fields using the event object attributes
        if not event.event_id:
            validation_errors.append("Missing required field: id")

        if not event.event_type:
            validation_errors.append("Missing required field: type")

        if event.timestamp is None or event.timestamp == "":
            validation_errors.append("Missing required field: timestamp")

        if event.user_id is None or event.user_id == "":
            validation_errors.append("Missing required field: user_id")

        if not event.session_id:
            validation_errors.append("Missing required field: session_id")

        # Validate field types and values
        if event.event_type and event.event_type not in self.config.allowed_event_types:
            validation_errors.append(f"Invalid event type: {event.event_type}")

        if event.user_id is not None and (
            not isinstance(event.user_id, int) or event.user_id <= 0
        ):
            validation_errors.append(f"Invalid user_id: {event.user_id}")

        if event.timestamp is not None and not isinstance(event.timestamp, int):
            validation_errors.append(f"Invalid timestamp: {event.timestamp}")

        # Validate event ID uniqueness (placeholder)
        # Would check against database for duplicate IDs

        processing_time_ms = int(
            (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        )

        return ExtendedValidatedWebappEvent(
            event=event,
            is_valid=len(validation_errors) == 0,
            validation_errors=validation_errors,
            processing_time_ms=processing_time_ms,
            timestamp=start_time,
        )

    async def _store_event(self, event: ExtendedWebappEvent) -> None:
        """Store event in database using existing EventService."""
        try:
            # Convert webapp event to database Event format
            event_service = EventService(self.session)

            await event_service.create_event(
                event_id=event.event_id,
                user_id=event.user_id,
                chat_id=None,  # Webapp events don't have chat_id by default
                event_type=f"webapp_{event.event_type}",
                event_subtype=event.event_subtype,
                data={
                    "webapp_data": event.data,
                    "session_id": event.session_id,
                    "metadata": event.metadata.data if event.metadata else None,
                },
                button_text=None,
                callback_data=None,
                status="unread",
            )

        except Exception as e:
            logger.error(f"Error storing event {event.event_id}: {e}", exc_info=True)
            raise

    async def get_queued_events(
        self, limit: int = 100, event_types: Optional[list[str]] = None
    ) -> list[ExtendedWebappEvent]:
        """Get queued events for processing."""
        try:
            events = self._event_queue[:limit]

            if event_types:
                events = [e for e in events if e.event_type in event_types]

            return events

        except Exception as e:
            logger.error(f"Error getting queued events: {e}", exc_info=True)
            return []

    async def mark_events_processed(self, event_ids: list[str]) -> int:
        """Mark events as processed and remove from queue."""
        try:
            # Remove from queue
            initial_count = len(self._event_queue)
            self._event_queue = [
                e for e in self._event_queue if e.event_id not in event_ids
            ]

            # Update database status
            event_service = EventService(self.session)
            await event_service.mark_events_as_read(event_ids)

            processed_count = initial_count - len(self._event_queue)
            logger.info(f"Marked {processed_count} events as processed")

            return processed_count

        except Exception as e:
            logger.error(f"Error marking events processed: {e}", exc_info=True)
            return 0

    # ============================================================================
    # WEBAPP STATE MANAGEMENT
    # ============================================================================

    async def get_webapp_state(self) -> ExtendedWebappState:
        """Get current webapp system state."""
        # Get active sessions from database
        stmt = select(WebappSessionModel).where(WebappSessionModel.is_active)
        result = await self.session.execute(stmt)
        active_sessions = result.scalars().all()

        # Get active tokens from database
        token_stmt = select(WebappTokenModel).where(WebappTokenModel.is_active)
        token_result = await self.session.execute(token_stmt)
        active_tokens = token_result.scalars().all()

        # Build session state dict with proper type conversion
        sessions_state: dict[str, ExtendedWebappSessionState] = {}
        for session in active_sessions:
            # Convert SQLAlchemy model fields to proper types
            session_game_state: Optional[dict[str, Any]] = None
            if hasattr(session, "game_state") and session.game_state is not None:
                session_game_state = dict(session.game_state)

            session_user_prefs: dict[str, Any] = {}
            if hasattr(session, "user_preferences") and isinstance(
                session.user_preferences, dict
            ):
                session_user_prefs = dict(session.user_preferences)

            session_temp_data: dict[str, Any] = {}
            if hasattr(session, "temporary_data") and isinstance(
                session.temporary_data, dict
            ):
                session_temp_data = dict(session.temporary_data)

            session_error_state: Optional[dict[str, Union[str, int, float]]] = None
            if hasattr(session, "error_state") and session.error_state is not None:
                session_error_state = dict(session.error_state)

            session_screen_history: list[str] = []
            if hasattr(session, "screen_history") and session.screen_history:
                session_screen_history = list(session.screen_history)

            sessions_state[session.session_id] = ExtendedWebappSessionState(
                session_id=session.session_id,
                user_id=session.user_id,
                current_screen=session.current_screen,
                screen_history=session_screen_history,
                game_state=session_game_state,
                user_preferences=session_user_prefs,
                temporary_data=session_temp_data,
                error_state=session_error_state,
                last_interaction=session.last_activity.isoformat(),
                is_active=session.is_active,
            )

        # Build token state dict with proper type conversion
        tokens_state: dict[str, ExtendedWebappTokenData] = {}
        for token in active_tokens:
            # Convert SQLAlchemy model fields to proper types
            token_metadata: Optional[dict[str, Any]] = None
            if token.session_metadata is not None:
                token_metadata = dict(token.session_metadata)

            # Ensure token_type is a valid literal
            token_type_literal: TokenType = "session"  # default
            if token.token_type in ["session", "admin", "api"]:
                # Type assertion to satisfy mypy
                token_type_literal = token.token_type  # type: ignore

            tokens_state[token.token_id] = ExtendedWebappTokenData(
                token_id=token.token_id,
                user_id=token.user_id,
                admin_id=token.admin_id,
                token_type=token_type_literal,
                permissions=list(token.permissions) if token.permissions else [],
                created_at=token.created_at.isoformat(),
                expires_at=token.expires_at.isoformat(),
                last_used_at=token.last_used_at.isoformat()
                if token.last_used_at
                else None,
                usage_count=token.usage_count,
                max_uses=token.max_uses,
                is_active=token.is_active,
                metadata=token_metadata,
            )

        return ExtendedWebappState(
            config=self.config,
            active_sessions=sessions_state,
            event_queue=self._event_queue,
            active_tokens=tokens_state,
            system_metrics=SystemMetricsDict(
                {
                    "active_sessions": len(active_sessions),
                    "active_tokens": len(active_tokens),
                    "queued_events": len(self._event_queue),
                    "memory_usage_mb": 0,  # Would calculate actual usage
                }
            ),
            last_cleanup=datetime.now(timezone.utc).isoformat(),
        )

    async def get_status(self) -> ExtendedWebappStatusResponse:
        """Get webapp system status for health checks."""
        try:
            # Get active sessions and tokens from database
            sessions_stmt = select(WebappSessionModel).where(
                WebappSessionModel.is_active
            )
            sessions_result = await self.session.execute(sessions_stmt)
            active_sessions = len(sessions_result.scalars().all())

            queued_events = len(self._event_queue)

            # Determine status based on metrics
            if queued_events > 5000:
                status_literal: WebappStatus = "unhealthy"
            elif queued_events > 1000:
                status_literal = "degraded"
            else:
                status_literal = "healthy"

            return ExtendedWebappStatusResponse(
                status=status_literal,
                version="1.0.0",  # Would get from package
                uptime_seconds=0,  # Would calculate actual uptime
                active_sessions=active_sessions,
                events_processed_today=0,  # Would get from database
                system_load=None,  # Would get actual system metrics
                last_error=None,
            )

        except Exception as e:
            logger.error(f"Error getting status: {e}", exc_info=True)
            return ExtendedWebappStatusResponse(
                status="unhealthy",
                version="1.0.0",
                uptime_seconds=0,
                active_sessions=0,
                events_processed_today=0,
                system_load=None,
                last_error=str(e),
            )

    # ============================================================================
    # P2P ROOM MANAGEMENT
    # ============================================================================

    async def create_p2p_room(
        self,
        room_id: str,
        name: str,
        created_by: UserID,
        game_type: str,
        max_players: int = 4,
        is_private: bool = False,
        password: StringOrNone = None,
    ) -> ExtendedWebappP2PRoomInfo:
        """Create a new P2P room for multiplayer games."""
        # This would integrate with a room management system
        # For now, return a mock room info
        return ExtendedWebappP2PRoomInfo(
            room_id=room_id,
            name=name,
            created_by=created_by,
            created_at=datetime.now(timezone.utc).isoformat(),
            max_players=max_players,
            current_players=[],  # Would track actual players
            game_type=game_type,
            is_private=is_private,
            password_hash=self._hash_token(password) if password else None,
            metadata=None,
        )
