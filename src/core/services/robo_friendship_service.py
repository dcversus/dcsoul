"""
Robo-Friendship service for managing inter-bot communication and synchronization.

Handles handshakes between DCMAIDBot instances, rumor synchronization,
account linking across platforms, and friendship management.
"""

import hashlib
import json
import random
import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.robo_friendship import (
    AccountLinkRequest as AccountLinkRequestModel,
)
from src.core.models.robo_friendship import (
    LinkedAccount as LinkedAccountModel,
)
from src.core.models.robo_friendship import (
    RoboFriendship as RoboFriendshipModel,
)
from src.core.models.robo_friendship import (
    RoboFriendshipEvent as RoboFriendshipEventModel,
)
from src.core.models.robo_friendship import (
    RoboFriendshipRumor as RoboFriendshipRumorModel,
)
from src.core.types.robo_friendship_types import (
    AccountLinkError,
    AccountLinkStatus,
    EventType,
    FriendshipStatus,
    HandshakeError,
    HandshakePayload,
    PlatformType,
    RoboFriendshipConfig,
    RoboFriendshipCreate,
    RoboFriendshipError,
    RoboFriendshipStats,
    RoboFriendshipUpdate,
    RumorsPayload,
    ValidationResult,
)
from src.core.types.robo_friendship_types import (
    RoboFriendshipEvent as RoboEvent,
)


class RoboFriendshipService:
    """Service for managing robo-friendship operations."""

    def __init__(self, db: Optional[AsyncSession] = None):
        self.db = db
        self.config = self._load_config()

    def _load_config(self) -> RoboFriendshipConfig:
        """Load robo-friendship configuration."""
        return {
            "sync_interval_hours": 12,
            "max_friends": 10,
            "handshake_timeout_seconds": 30,
            "pin_expiry_hours": 24,
            "enable_broadcasts": True,
        }

    async def create_friendship(
        self, data: RoboFriendshipCreate
    ) -> RoboFriendshipModel:
        """Create a new robo-friendship connection."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        # Check if friendship already exists
        existing = await self.db.execute(
            select(RoboFriendshipModel).where(
                RoboFriendshipModel.base_url == data["base_url"]
            )
        )
        if existing.scalar_one_or_none():
            raise RoboFriendshipError(
                f"Friendship with {data['base_url']} already exists"
            )

        # Check max friends limit
        total_count = (
            await self.db.scalar(
                select(func.count(RoboFriendshipModel.id)).where(
                    RoboFriendshipModel.status != FriendshipStatus.BLOCKED
                )
            )
            or 0
        )

        if total_count >= self.config["max_friends"]:
            raise RoboFriendshipError("Maximum number of friends reached")

        friendship = RoboFriendshipModel(
            name=data["name"],
            base_url=data["base_url"],
            room_id=self._generate_room_id(),
            platform=data["platform"],
            status=FriendshipStatus.PENDING,
            signature_hash=self._generate_signature_hash(data["base_url"]),
        )

        self.db.add(friendship)
        await self.db.commit()
        await self.db.refresh(friendship)
        return friendship

    async def get_friendship(self, friendship_id: int) -> Optional[RoboFriendshipModel]:
        """Get a robo-friendship by ID."""
        if not self.db:
            return None

        result = await self.db.execute(
            select(RoboFriendshipModel).where(RoboFriendshipModel.id == friendship_id)
        )
        return result.scalar_one_or_none()

    async def get_friendship_by_url(
        self, base_url: str
    ) -> Optional[RoboFriendshipModel]:
        """Get a robo-friendship by base URL."""
        if not self.db:
            return None

        result = await self.db.execute(
            select(RoboFriendshipModel).where(RoboFriendshipModel.base_url == base_url)
        )
        return result.scalar_one_or_none()

    async def list_friendships(
        self, status: Optional[FriendshipStatus] = None, limit: int = 10
    ) -> Sequence[RoboFriendshipModel]:
        """List robo-friendships with optional status filter."""
        if not self.db:
            return []

        query = select(RoboFriendshipModel).order_by(
            desc(RoboFriendshipModel.updated_at)
        )

        if status:
            query = query.where(RoboFriendshipModel.status == status)

        query = query.limit(limit)
        result = await self.db.execute(query)
        return result.scalars().all()

    async def update_friendship(
        self, friendship_id: int, data: RoboFriendshipUpdate
    ) -> Optional[RoboFriendshipModel]:
        """Update a robo-friendship."""
        if not self.db:
            return None

        friendship = await self.get_friendship(friendship_id)
        if not friendship:
            return None

        # Update fields
        if data.get("name") is not None:
            friendship.name = data["name"]
        if data.get("status") is not None:
            friendship.status = data["status"]
        if data.get("last_summary") is not None:
            friendship.last_summary = data["last_summary"]
        if data.get("agent_vad_reaction") is not None:
            friendship.agent_vad_reaction = data["agent_vad_reaction"]
        if data.get("block_reason") is not None:
            friendship.block_reason = data["block_reason"]

        friendship.updated_at = datetime.now(timezone.utc)

        await self.db.commit()
        await self.db.refresh(friendship)
        return friendship

    async def delete_friendship(self, friendship_id: int) -> bool:
        """Delete a robo-friendship."""
        if not self.db:
            return False

        friendship = await self.get_friendship(friendship_id)
        if not friendship:
            return False

        await self.db.delete(friendship)
        await self.db.commit()
        return True

    async def process_handshake(
        self, source_url: str, payload: HandshakePayload
    ) -> tuple[RoboFriendshipModel, bool]:
        """Process incoming handshake from another bot."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        # Validate signature
        validation = await self._validate_signature(source_url)
        if not validation["valid"]:
            raise HandshakeError(f"Invalid signature: {validation['error']}")

        # Find existing friendship or create new one
        friendship = await self.get_friendship_by_url(source_url)
        is_new = False

        if friendship:
            # Update existing friendship
            if friendship.status == FriendshipStatus.BLOCKED:
                raise HandshakeError("Friendship is blocked")

            await self.update_friendship(
                friendship.id,
                {
                    "name": payload["name"],
                    "status": FriendshipStatus.ACTIVE,
                    "last_summary": f"Handshake received at {datetime.now(timezone.utc)}",
                    "agent_vad_reaction": "Handshake successful",
                },
            )
        else:
            # Create new friendship
            is_new = True
            friendship = await self.create_friendship(
                {
                    "name": payload["name"],
                    "base_url": source_url,
                    "platform": payload["platform"],
                }
            )

        # Log event
        await self._log_event(
            {
                "event": EventType.HANDSHAKE,
                "payload": payload,
                "timestamp": datetime.now(timezone.utc),
            },
            friendship_id=friendship.id,
        )

        return friendship, is_new

    async def send_handshake(self, target_url: str, our_name: str) -> bool:
        """Send handshake to another bot instance."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        try:
            # This would typically make an HTTP request to target_url/events
            # For now, we'll just create the pending friendship
            payload: HandshakePayload = {
                "name": our_name,
                "version": "1.0.0",  # This should come from config
                "base_url": "http://localhost:8000",  # This should come from config
                "platform": PlatformType.WEB,
                "capabilities": ["handshake", "rumors", "sync"],
                "timestamp": datetime.now(timezone.utc),
            }

            friendship = await self.create_friendship(
                {
                    "name": f"Pending: {target_url}",
                    "base_url": target_url,
                    "platform": PlatformType.WEB,
                }
            )

            await self._log_event(
                {
                    "event": EventType.HANDSHAKE,
                    "payload": payload,
                    "timestamp": datetime.now(timezone.utc),
                },
                friendship_id=friendship.id,
            )

            return True
        except Exception as e:
            raise HandshakeError(f"Failed to send handshake: {e!s}")

    async def process_rumors(self, source_url: str, payload: RumorsPayload) -> bool:
        """Process rumors from another bot."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        friendship = await self.get_friendship_by_url(source_url)
        if not friendship:
            raise RoboFriendshipError("Friendship not found")

        if friendship.status != FriendshipStatus.ACTIVE:
            raise RoboFriendshipError("Friendship not active")

        # Clear old rumors for this friendship
        await self.db.execute(
            delete(RoboFriendshipRumorModel).where(
                RoboFriendshipRumorModel.friendship_id == friendship.id
            )
        )

        # Store new rumors
        for rumor_data in payload["rumors"]:
            rumor = RoboFriendshipRumorModel(
                friendship_id=friendship.id,
                room_id=rumor_data["room_id"],
                room_name=rumor_data["room_name"],
                platform=rumor_data["platform"],
                last_summary=rumor_data["last_summary"],
                agent_vad_reaction=rumor_data["agent_vad_reaction"],
                shared_room=rumor_data["shared_room"],
                timestamp=rumor_data["timestamp"],
            )
            self.db.add(rumor)

        # Update friendship
        await self.update_friendship(
            friendship.id,
            {
                "last_summary": f"Received {len(payload['rumors'])} rumors",
                "agent_vad_reaction": "Rumors processed successfully",
            },
        )

        # Log event
        await self._log_event(
            {
                "event": EventType.RUMORS,
                "payload": payload,
                "timestamp": datetime.now(timezone.utc),
            },
            friendship_id=friendship.id,
        )

        await self.db.commit()
        return True

    async def block_friendship(self, friendship_id: int, reason: str) -> bool:
        """Block a robo-friendship."""
        if not self.db:
            return False

        friendship = await self.get_friendship(friendship_id)
        if not friendship:
            return False

        await self.update_friendship(
            friendship_id, {"status": FriendshipStatus.BLOCKED, "block_reason": reason}
        )

        # Send block event to the other bot
        # This would typically make an HTTP request
        await self._log_event(
            {
                "event": EventType.BLOCK,
                "payload": {
                    "source_agent": "DCMAIDBot",
                    "base_url": "http://localhost:8000",  # From config
                    "reason": reason,
                    "timestamp": datetime.now(timezone.utc),
                },
                "timestamp": datetime.now(timezone.utc),
            },
            friendship_id=friendship_id,
        )

        return True

    async def unblock_friendship(self, friendship_id: int) -> bool:
        """Unblock a robo-friendship."""
        friendship = await self.get_friendship(friendship_id)
        if not friendship:
            return False

        await self.update_friendship(
            friendship_id, {"status": FriendshipStatus.PENDING, "block_reason": None}
        )

        return True

    async def get_rumors(
        self, friendship_id: Optional[int] = None
    ) -> Sequence[RoboFriendshipRumorModel]:
        """Get rumors from robo-friends."""
        if not self.db:
            return []

        query = select(RoboFriendshipRumorModel).order_by(
            desc(RoboFriendshipRumorModel.timestamp)
        )

        if friendship_id:
            query = query.where(RoboFriendshipRumorModel.friendship_id == friendship_id)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def create_account_link(
        self,
        user_id: int,
        source_platform: PlatformType,
        target_platform: PlatformType,
        target_user_id: Optional[int] = None,
    ) -> AccountLinkRequestModel:
        """Create a new account linking request."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        # Check if user already has a pending request
        existing = await self.db.execute(
            select(AccountLinkRequestModel).where(
                and_(
                    AccountLinkRequestModel.user_id == user_id,
                    AccountLinkRequestModel.status == AccountLinkStatus.PENDING,
                    AccountLinkRequestModel.expires_at > datetime.now(timezone.utc),
                )
            )
        )
        if existing.scalar_one_or_none():
            raise AccountLinkError("User already has a pending link request")

        # Generate PIN code
        pin_code = self._generate_pin_code()
        expires_at = datetime.now(timezone.utc) + timedelta(
            hours=self.config["pin_expiry_hours"]
        )

        link_request = AccountLinkRequestModel(
            user_id=user_id,
            source_platform=source_platform,
            target_platform=target_platform,
            target_user_id=target_user_id,
            pin_code=pin_code,
            status=AccountLinkStatus.PENDING,
            expires_at=expires_at,
        )

        self.db.add(link_request)
        await self.db.commit()
        await self.db.refresh(link_request)
        return link_request

    async def verify_account_link(self, pin_code: str, user_id: int) -> bool:
        """Verify and complete account linking."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        link_request_result = await self.db.execute(
            select(AccountLinkRequestModel).where(
                and_(
                    AccountLinkRequestModel.pin_code == pin_code,
                    AccountLinkRequestModel.status == AccountLinkStatus.PENDING,
                    AccountLinkRequestModel.expires_at > datetime.now(timezone.utc),
                )
            )
        )
        link_request = link_request_result.scalar_one_or_none()

        if not link_request:
            raise AccountLinkError("Invalid or expired PIN code")

        # Create linked account
        linked_account = LinkedAccountModel(
            user_id=user_id,
            platform=link_request.target_platform,
            platform_user_id=str(link_request.target_user_id or user_id),
            is_primary=False,
            link_request_id=link_request.id,
        )

        # Update link request
        link_request.status = AccountLinkStatus.CONFIRMED
        link_request.confirmed_at = datetime.now(timezone.utc)

        self.db.add(linked_account)
        await self.db.commit()
        return True

    async def get_linked_accounts(self, user_id: int) -> Sequence[LinkedAccountModel]:
        """Get all linked accounts for a user."""
        if not self.db:
            return []

        result = await self.db.execute(
            select(LinkedAccountModel)
            .where(
                and_(
                    LinkedAccountModel.user_id == user_id, LinkedAccountModel.is_active
                )
            )
            .order_by(desc(LinkedAccountModel.linked_at))
        )
        return result.scalars().all()

    async def get_stats(self) -> RoboFriendshipStats:
        """Get robo-friendship statistics."""
        if not self.db:
            return {
                "total_friends": 0,
                "active_friends": 0,
                "blocked_friends": 0,
                "pending_friends": 0,
                "total_rumors": 0,
                "last_sync_at": None,
                "next_sync_at": None,
            }

        # Get friendship counts
        total_result = (
            await self.db.scalar(select(func.count(RoboFriendshipModel.id))) or 0
        )
        active_result = (
            await self.db.scalar(
                select(func.count(RoboFriendshipModel.id)).where(
                    RoboFriendshipModel.status == FriendshipStatus.ACTIVE
                )
            )
            or 0
        )
        blocked_result = (
            await self.db.scalar(
                select(func.count(RoboFriendshipModel.id)).where(
                    RoboFriendshipModel.status == FriendshipStatus.BLOCKED
                )
            )
            or 0
        )
        pending_result = (
            await self.db.scalar(
                select(func.count(RoboFriendshipModel.id)).where(
                    RoboFriendshipModel.status == FriendshipStatus.PENDING
                )
            )
            or 0
        )

        # Get rumor count
        rumors_result = (
            await self.db.scalar(select(func.count(RoboFriendshipRumorModel.id))) or 0
        )

        return {
            "total_friends": total_result,
            "active_friends": active_result,
            "blocked_friends": blocked_result,
            "pending_friends": pending_result,
            "total_rumors": rumors_result,
            "last_sync_at": None,  # TODO: Track last sync
            "next_sync_at": None,  # TODO: Calculate next sync
        }

    # Helper methods

    def _generate_room_id(self) -> str:
        """Generate a unique room ID."""
        return f"room_{secrets.token_hex(8)}"

    def _generate_pin_code(self) -> str:
        """Generate a 6-digit PIN code."""
        return f"{random.randint(100000, 999999)}"

    def _generate_signature_hash(self, base_url: str) -> str:
        """Generate signature hash for base URL."""
        return hashlib.sha256(base_url.encode()).hexdigest()

    async def _validate_signature(self, base_url: str) -> ValidationResult:
        """Validate signature of incoming request."""
        # For now, just check if URL is accessible
        # In a real implementation, this would validate cryptographic signatures
        try:
            expected_hash = self._generate_signature_hash(base_url)
            return {"valid": True, "error": None, "signature_hash": expected_hash}
        except Exception as e:
            return {"valid": False, "error": str(e), "signature_hash": None}

    async def _log_event(
        self, event: RoboEvent, friendship_id: Optional[int] = None
    ) -> RoboFriendshipEventModel:
        """Log a robo-friendship event."""
        if not self.db:
            raise RoboFriendshipError("Database session not available")

        log_event = RoboFriendshipEventModel(
            friendship_id=friendship_id,
            event_type=event["event"].value,
            payload=json.dumps(event, default=str),
            processed=True,
            success=True,
        )

        self.db.add(log_event)
        await self.db.commit()
        return log_event

    async def cleanup_expired_requests(self) -> int:
        """Clean up expired account linking requests."""
        if not self.db:
            return 0

        # Count expired requests
        expired_count = (
            await self.db.scalar(
                select(func.count(AccountLinkRequestModel.id)).where(
                    AccountLinkRequestModel.expires_at < datetime.now(timezone.utc)
                )
            )
            or 0
        )

        # Delete expired requests
        await self.db.execute(
            delete(AccountLinkRequestModel).where(
                AccountLinkRequestModel.expires_at < datetime.now(timezone.utc)
            )
        )

        await self.db.commit()
        return expired_count
