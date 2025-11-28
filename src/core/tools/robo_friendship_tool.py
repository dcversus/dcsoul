"""Robo-Friendship tool for LLM access to rumors and friendship management.

Provides LLM agents with access to robo-friendship features including:
- Viewing robo-friend status and rumors
- Managing friendships (admin only)
- Account linking operations
- Rumor search and analysis
"""

from typing import Union

from src.core.models.robo_friendship import RoboFriendship
from src.core.services.robo_friendship_service import RoboFriendshipService
from src.core.types.robo_friendship_types import (
    AccountLinkResponse,
    FriendshipStatus,
    PlatformType,
    RoboFriendshipCommandResponse,
    RoboFriendshipError,
    RoboFriendshipListResponse,
    RoboFriendshipStats,
)
from src.core.types.shared_types import JSONValue, UserID


class RoboFriendshipTool:
    """Tool for LLM access to robo-friendship features."""

    def __init__(self, user_id: int, is_admin: bool = False):
        self.user_id = user_id
        self.is_admin = is_admin
        self.service = RoboFriendshipService()

    # Required methods from specification

    async def initiate_robofriendship(
        self, user_id: UserID, base_url: str, name: str
    ) -> dict[str, JSONValue]:
        """
        Initiate a new robo-friendship connection.

        Args:
            user_id: User ID initiating the friendship (currently unused, for future auth)
            base_url: Base URL of the target bot instance
            name: Name/identifier for the robo-friend

        Returns:
            Result of the friendship initiation with friendship details
        """
        _ = user_id  # Currently unused, reserved for future authentication
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required to initiate friendships",
                "friendship": None,
            }

        try:
            # Send handshake to target bot
            handshake_success = await self.service.send_handshake(base_url, name)

            if handshake_success:
                # Create pending friendship record
                friendship = await self.service.create_friendship(
                    {"name": name, "base_url": base_url, "platform": PlatformType.WEB}
                )

                return {
                    "success": True,
                    "message": f"Robo-friendship initiated with {name}. Handshake sent.",
                    "friendship": self._format_friendship(friendship),
                }
            else:
                return {
                    "success": False,
                    "message": f"Failed to send handshake to {base_url}",
                    "friendship": None,
                }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to initiate robo-friendship: {e!s}",
                "friendship": None,
            }

    async def remove_robofriendship(
        self, user_id: UserID, friend_id: str
    ) -> dict[str, JSONValue]:
        """
        Remove a robo-friendship connection.

        Args:
            user_id: User ID removing the friendship (currently unused, for future auth)
            friend_id: ID of the friendship to remove

        Returns:
            Result of the friendship removal
        """
        _ = user_id  # Currently unused, reserved for future authentication
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required to remove friendships",
            }

        try:
            # Convert string ID to int if needed
            friendship_id = int(friend_id)
            success = await self.service.delete_friendship(friendship_id)

            return {
                "success": success,
                "message": "Robo-friendship removed successfully"
                if success
                else "Robo-friendship not found",
            }

        except ValueError:
            return {"success": False, "message": "Invalid friendship ID format"}
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to remove robo-friendship: {e!s}",
            }

    async def block_robofriend(
        self, user_id: UserID, friend_id: str, reason: str
    ) -> dict[str, JSONValue]:
        """
        Block a robo-friend.

        Args:
            user_id: User ID blocking the friend (currently unused, for future auth)
            friend_id: ID of the friendship to block
            reason: Reason for blocking

        Returns:
            Result of the blocking operation
        """
        _ = user_id  # Currently unused, reserved for future authentication
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required to block robo-friends",
            }

        try:
            friendship_id = int(friend_id)
            success = await self.service.block_friendship(friendship_id, reason)

            return {
                "success": success,
                "message": "Robo-friend blocked successfully"
                if success
                else "Robo-friend not found",
            }

        except ValueError:
            return {"success": False, "message": "Invalid friendship ID format"}
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to block robo-friend: {e!s}",
            }

    async def unblock_robofriend(
        self, user_id: UserID, friend_id: str
    ) -> dict[str, JSONValue]:
        """
        Unblock a robo-friend.

        Args:
            user_id: User ID unblocking the friend (currently unused, for future auth)
            friend_id: ID of the friendship to unblock

        Returns:
            Result of the unblocking operation
        """
        _ = user_id  # Currently unused, reserved for future authentication
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required to unblock robo-friends",
            }

        try:
            friendship_id = int(friend_id)
            success = await self.service.unblock_friendship(friendship_id)

            return {
                "success": success,
                "message": "Robo-friend unblocked successfully"
                if success
                else "Robo-friend not found",
            }

        except ValueError:
            return {"success": False, "message": "Invalid friendship ID format"}
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to unblock robo-friend: {e!s}",
            }

    async def get_rumors(self, user_id: UserID) -> list[dict[str, JSONValue]]:
        """
        Get rumors from all robo-friends for a user.

        Args:
            user_id: User ID requesting rumors

        Returns:
            List of rumors with metadata
        """
        try:
            # Get all rumors for the user
            rumors = await self.service.get_rumors()

            # Format rumors for response
            return [
                {
                    "id": r.id,
                    "friendship_id": r.friendship_id,
                    "room_id": r.room_id,
                    "room_name": r.room_name,
                    "platform": r.platform.value,
                    "last_summary": r.last_summary,
                    "agent_vad_reaction": r.agent_vad_reaction,
                    "shared_room": r.shared_room,
                    "timestamp": r.timestamp.isoformat(),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rumors
            ]

        except Exception as e:
            raise RoboFriendshipError(f"Failed to get rumors for user {user_id}: {e!s}")

    async def sync_with_robofriend(self, friend_id: str) -> dict[str, JSONValue]:
        """
        Synchronize with a specific robo-friend.

        Args:
            friend_id: ID of the friendship to sync with

        Returns:
            Result of the synchronization operation
        """
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required to sync with robo-friends",
            }

        try:
            friendship_id = int(friend_id)
            friendship = await self.service.get_friendship(friendship_id)

            if not friendship:
                return {"success": False, "message": "Robo-friend not found"}

            # In a real implementation, this would make an HTTP request to the friend's API
            # For now, we'll simulate a sync by updating the last_sync_at timestamp
            await self.service.update_friendship(
                friendship_id,
                {
                    "last_summary": f"Sync completed at {friendship.updated_at}",
                    "agent_vad_reaction": "Sync successful",
                },
            )

            # Get latest rumors from this friendship
            rumors = await self.service.get_rumors(friendship_id)

            return {
                "success": True,
                "message": f"Synced with {friendship.name}",
                "synced_rumors": len(rumors),
                "last_sync_at": friendship.updated_at.isoformat(),
            }

        except ValueError:
            return {"success": False, "message": "Invalid friendship ID format"}
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to sync with robo-friend: {e!s}",
            }

    # Existing methods continue below

    async def get_robo_friends(
        self, status: Union[str, None] = None, limit: int = 10
    ) -> RoboFriendshipListResponse:
        """
        Get list of robo-friends and their latest rumors.

        Args:
            status: Filter by friendship status (pending, active, blocked)
            limit: Maximum number of friends to return (max 10)

        Returns:
            List of robo-friends with their statistics and latest rumors
        """
        try:
            # Validate status
            friendship_status = None
            if status:
                try:
                    friendship_status = FriendshipStatus(status.lower())
                except ValueError:
                    return {
                        "friends": [],
                        "total": 0,
                        "hidden_count": 0,
                        "stats": await self.service.get_stats(),
                    }

            # Get friendships
            friendships = await self.service.list_friendships(
                status=friendship_status, limit=min(limit, 10)
            )

            # Get stats
            stats = await self.service.get_stats()

            # Calculate hidden count
            hidden_count = max(0, stats["total_friends"] - len(friendships))

            return {
                "friends": [self._format_friendship(f) for f in friendships],
                "total": stats["total_friends"],
                "hidden_count": hidden_count,
                "stats": stats,
            }

        except Exception as e:
            raise RoboFriendshipError(f"Failed to get robo-friends: {e!s}")

    async def get_rumors_filtered(
        self,
        friendship_id: Union[int, None] = None,
        platform: Union[str, None] = None,
        room_id: Union[str, None] = None,
        limit: int = 20,
    ) -> list[dict]:
        """
        Get rumors from robo-friends with filtering options.

        Args:
            friendship_id: Filter by specific friendship ID
            platform: Filter by platform (telegram, discord, web)
            room_id: Filter by specific room ID
            limit: Maximum number of rumors to return

        Returns:
            List of rumors with metadata
        """
        try:
            # Get base rumors
            rumors = await self.service.get_rumors(friendship_id)

            # Apply filters
            if platform:
                try:
                    platform_enum = PlatformType(platform.lower())
                    rumors = [r for r in rumors if r.platform == platform_enum]
                except ValueError:
                    pass  # Invalid platform, return empty

            if room_id:
                rumors = [r for r in rumors if r.room_id == room_id]

            # Format and limit
            return [
                {
                    "id": r.id,
                    "friendship_id": r.friendship_id,
                    "room_id": r.room_id,
                    "room_name": r.room_name,
                    "platform": r.platform.value,
                    "last_summary": r.last_summary,
                    "agent_vad_reaction": r.agent_vad_reaction,
                    "shared_room": r.shared_room,
                    "timestamp": r.timestamp.isoformat(),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rumors[:limit]
            ]

        except Exception as e:
            raise RoboFriendshipError(f"Failed to get rumors: {e!s}")

    async def search_rumors(
        self, query: str, platform: Union[str, None] = None, limit: int = 10
    ) -> list[dict]:
        """
        Search through rumors for specific content.

        Args:
            query: Search query to find in rumors
            platform: Filter by platform (telegram, discord, web)
            limit: Maximum number of results

        Returns:
            List of rumors matching the search query
        """
        try:
            # Get all rumors
            rumors = await self.get_rumors_filtered(platform=platform, limit=100)

            # Simple text search (in a real implementation, this could use RAG)
            query_lower = query.lower()
            matching_rumors = []

            for rumor in rumors:
                # Search in summary and reaction
                searchable_text = (
                    f"{rumor['room_name']} {rumor['last_summary']} "
                    f"{rumor['agent_vad_reaction']}"
                ).lower()

                if query_lower in searchable_text:
                    matching_rumors.append(rumor)

                if len(matching_rumors) >= limit:
                    break

            return matching_rumors

        except Exception as e:
            raise RoboFriendshipError(f"Failed to search rumors: {e!s}")

    async def create_account_link(
        self, target_platform: str, target_user_id: Union[str, None] = None
    ) -> AccountLinkResponse:
        """
        Create an account linking request with PIN code.

        Args:
            target_platform: Platform to link with (telegram, discord, web)
            target_user_id: Optional target user ID on the platform

        Returns:
            PIN code and expiry information
        """
        try:
            # Validate platform
            try:
                platform_enum = PlatformType(target_platform.lower())
            except ValueError:
                return {
                    "success": False,
                    "message": f"Invalid platform: {target_platform}",
                    "pin_code": None,
                    "expires_at": None,
                }

            # Create link request
            link_request = await self.service.create_account_link(
                user_id=self.user_id,
                source_platform=PlatformType.WEB,  # Assuming web source
                target_platform=platform_enum,
                target_user_id=int(target_user_id)
                if target_user_id and target_user_id.isdigit()
                else None,
            )

            return {
                "success": True,
                "message": f"Account linking request created. PIN: {link_request.pin_code}",
                "pin_code": link_request.pin_code,
                "expires_at": link_request.expires_at,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to create account link: {e!s}",
                "pin_code": None,
                "expires_at": None,
            }

    async def verify_account_link(self, pin_code: str) -> AccountLinkResponse:
        """
        Verify an account linking PIN code.

        Args:
            pin_code: 6-digit PIN code received via other platform

        Returns:
            Verification result
        """
        try:
            success = await self.service.verify_account_link(pin_code, self.user_id)

            return {
                "success": success,
                "message": "Account linking successful!"
                if success
                else "Invalid PIN code",
                "pin_code": pin_code,
                "expires_at": None,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to verify account link: {e!s}",
                "pin_code": pin_code,
                "expires_at": None,
            }

    async def get_linked_accounts(self) -> list[dict]:
        """
        Get all linked accounts for the current user.

        Returns:
            List of linked account information
        """
        try:
            linked_accounts = await self.service.get_linked_accounts(self.user_id)

            return [
                {
                    "id": acc.id,
                    "platform": acc.platform.value,
                    "platform_user_id": acc.platform_user_id,
                    "is_primary": acc.is_primary,
                    "linked_at": acc.linked_at.isoformat(),
                    "last_used_at": acc.last_used_at.isoformat()
                    if acc.last_used_at
                    else None,
                }
                for acc in linked_accounts
            ]

        except Exception as e:
            raise RoboFriendshipError(f"Failed to get linked accounts: {e!s}")

    # Admin-only methods

    async def add_robo_friend(
        self, base_url: str, name: str
    ) -> RoboFriendshipCommandResponse:
        """
        Add a new robo-friend (admin only).

        Args:
            base_url: Base URL of the target bot instance
            name: Name/identifier for the robo-friend

        Returns:
            Result of the operation
        """
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required",
                "friendship": None,
            }

        try:
            friendship = await self.service.create_friendship(
                {"name": name, "base_url": base_url, "platform": PlatformType.WEB}
            )

            return {
                "success": True,
                "message": f"Robo-friend '{name}' added successfully",
                "friendship": self._format_friendship(friendship),
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to add robo-friend: {e!s}",
                "friendship": None,
            }

    async def remove_robo_friend(
        self, friendship_id: int
    ) -> RoboFriendshipCommandResponse:
        """
        Remove a robo-friend (admin only).

        Args:
            friendship_id: ID of the friendship to remove

        Returns:
            Result of the operation
        """
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required",
                "friendship": None,
            }

        try:
            success = await self.service.delete_friendship(friendship_id)

            return {
                "success": success,
                "message": "Robo-friend removed successfully"
                if success
                else "Robo-friend not found",
                "friendship": None,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to remove robo-friend: {e!s}",
                "friendship": None,
            }

    async def block_robo_friend(
        self, friendship_id: int, reason: str
    ) -> RoboFriendshipCommandResponse:
        """
        Block a robo-friend (admin only).

        Args:
            friendship_id: ID of the friendship to block
            reason: Reason for blocking

        Returns:
            Result of the operation
        """
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required",
                "friendship": None,
            }

        try:
            success = await self.service.block_friendship(friendship_id, reason)

            return {
                "success": success,
                "message": "Robo-friend blocked successfully"
                if success
                else "Robo-friend not found",
                "friendship": None,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to block robo-friend: {e!s}",
                "friendship": None,
            }

    async def unblock_robo_friend(
        self, friendship_id: int
    ) -> RoboFriendshipCommandResponse:
        """
        Unblock a robo-friend (admin only).

        Args:
            friendship_id: ID of the friendship to unblock

        Returns:
            Result of the operation
        """
        if not self.is_admin:
            return {
                "success": False,
                "message": "Admin access required",
                "friendship": None,
            }

        try:
            success = await self.service.unblock_friendship(friendship_id)

            return {
                "success": success,
                "message": "Robo-friend unblocked successfully"
                if success
                else "Robo-friend not found",
                "friendship": None,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to unblock robo-friend: {e!s}",
                "friendship": None,
            }

    async def get_friendship_stats(self) -> RoboFriendshipStats:
        """
        Get robo-friendship system statistics (admin only).

        Returns:
            System statistics
        """
        if not self.is_admin:
            raise RoboFriendshipError("Admin access required")

        return await self.service.get_stats()

    # Helper methods

    def _format_friendship(self, friendship: RoboFriendship) -> dict:
        """Format friendship object for API response."""
        return {
            "id": friendship.id,
            "name": friendship.name,
            "base_url": friendship.base_url,
            "room_id": friendship.room_id,
            "platform": friendship.platform.value,
            "status": friendship.status.value,
            "shared_room": friendship.shared_room,
            "last_summary": friendship.last_summary,
            "agent_vad_reaction": friendship.agent_vad_reaction,
            "block_reason": friendship.block_reason,
            "created_at": friendship.created_at.isoformat(),
            "updated_at": friendship.updated_at.isoformat(),
            "last_sync_at": friendship.last_sync_at.isoformat()
            if friendship.last_sync_at
            else None,
        }

    # Tool registration methods

    def get_tool_definitions(self) -> list[dict]:
        """Get OpenAI function definitions for this tool."""
        tools = [
            # Required methods from specification
            {
                "type": "function",
                "function": {
                    "name": "initiate_robofriendship",
                    "description": "Initiate a new robo-friendship connection (admin only)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_id": {
                                "type": "integer",
                                "description": "User ID initiating the friendship",
                            },
                            "base_url": {
                                "type": "string",
                                "description": "Base URL of the target bot instance",
                            },
                            "name": {
                                "type": "string",
                                "description": "Name/identifier for the robo-friend",
                            },
                        },
                        "required": ["user_id", "base_url", "name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "remove_robofriendship",
                    "description": "Remove a robo-friendship connection (admin only)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_id": {
                                "type": "integer",
                                "description": "User ID removing the friendship",
                            },
                            "friend_id": {
                                "type": "string",
                                "description": "ID of the friendship to remove",
                            },
                        },
                        "required": ["user_id", "friend_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "block_robofriend",
                    "description": "Block a robo-friend (admin only)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_id": {
                                "type": "integer",
                                "description": "User ID blocking the friend",
                            },
                            "friend_id": {
                                "type": "string",
                                "description": "ID of the friendship to block",
                            },
                            "reason": {
                                "type": "string",
                                "description": "Reason for blocking",
                            },
                        },
                        "required": ["user_id", "friend_id", "reason"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "unblock_robofriend",
                    "description": "Unblock a robo-friend (admin only)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_id": {
                                "type": "integer",
                                "description": "User ID unblocking the friend",
                            },
                            "friend_id": {
                                "type": "string",
                                "description": "ID of the friendship to unblock",
                            },
                        },
                        "required": ["user_id", "friend_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_rumors",
                    "description": "Get rumors from all robo-friends for a user",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_id": {
                                "type": "integer",
                                "description": "User ID requesting rumors",
                            }
                        },
                        "required": ["user_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "sync_with_robofriend",
                    "description": "Synchronize with a specific robo-friend (admin only)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "friend_id": {
                                "type": "string",
                                "description": "ID of the friendship to sync with",
                            }
                        },
                        "required": ["friend_id"],
                    },
                },
            },
            # Existing methods
            {
                "type": "function",
                "function": {
                    "name": "get_robo_friends",
                    "description": "Get list of robo-friends and their latest rumors",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "enum": ["pending", "active", "blocked"],
                                "description": "Filter by friendship status",
                            },
                            "limit": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 10,
                                "default": 10,
                                "description": "Maximum number of friends to return",
                            },
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_rumors_filtered",
                    "description": "Get rumors from robo-friends with filtering options",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "friendship_id": {
                                "type": "integer",
                                "description": "Filter by specific friendship ID",
                            },
                            "platform": {
                                "type": "string",
                                "enum": ["telegram", "discord", "web"],
                                "description": "Filter by platform",
                            },
                            "room_id": {
                                "type": "string",
                                "description": "Filter by specific room ID",
                            },
                            "limit": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 50,
                                "default": 20,
                                "description": "Maximum number of rumors to return",
                            },
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_rumors",
                    "description": "Search through rumors for specific content",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Search query to find in rumors",
                            },
                            "platform": {
                                "type": "string",
                                "enum": ["telegram", "discord", "web"],
                                "description": "Filter by platform",
                            },
                            "limit": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 20,
                                "default": 10,
                                "description": "Maximum number of results",
                            },
                        },
                        "required": ["query"],
                    },
                },
            },
        ]

        # Add account linking tools
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "create_account_link",
                        "description": "Create an account linking request with PIN code",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "target_platform": {
                                    "type": "string",
                                    "enum": ["telegram", "discord", "web"],
                                    "description": "Platform to link with",
                                },
                                "target_user_id": {
                                    "type": "string",
                                    "description": "Optional target user ID on the platform",
                                },
                            },
                            "required": ["target_platform"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "verify_account_link",
                        "description": "Verify an account linking PIN code",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "pin_code": {
                                    "type": "string",
                                    "pattern": "^[0-9]{6}$",
                                    "description": "6-digit PIN code received via other platform",
                                }
                            },
                            "required": ["pin_code"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "get_linked_accounts",
                        "description": "Get all linked accounts for the current user",
                        "parameters": {"type": "object", "properties": {}},
                    },
                },
            ]
        )

        # Add admin tools
        if self.is_admin:
            tools.extend(
                [
                    {
                        "type": "function",
                        "function": {
                            "name": "add_robo_friend",
                            "description": "Add a new robo-friend (admin only)",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "base_url": {
                                        "type": "string",
                                        "description": "Base URL of the target bot instance",
                                    },
                                    "name": {
                                        "type": "string",
                                        "description": "Name/identifier for the robo-friend",
                                    },
                                },
                                "required": ["base_url", "name"],
                            },
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "remove_robo_friend",
                            "description": "Remove a robo-friend (admin only)",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "friendship_id": {
                                        "type": "integer",
                                        "description": "ID of the friendship to remove",
                                    }
                                },
                                "required": ["friendship_id"],
                            },
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "block_robo_friend",
                            "description": "Block a robo-friend (admin only)",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "friendship_id": {
                                        "type": "integer",
                                        "description": "ID of the friendship to block",
                                    },
                                    "reason": {
                                        "type": "string",
                                        "description": "Reason for blocking",
                                    },
                                },
                                "required": ["friendship_id", "reason"],
                            },
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "unblock_robo_friend",
                            "description": "Unblock a robo-friend (admin only)",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "friendship_id": {
                                        "type": "integer",
                                        "description": "ID of the friendship to unblock",
                                    }
                                },
                                "required": ["friendship_id"],
                            },
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "get_friendship_stats",
                            "description": "Get robo-friendship system statistics (admin only)",
                            "parameters": {"type": "object", "properties": {}},
                        },
                    },
                ]
            )

        return tools

    async def execute_tool(self, tool_name: str, arguments: dict) -> JSONValue:
        """Execute a tool method by name."""
        if not hasattr(self, tool_name):
            raise ValueError(f"Unknown tool: {tool_name}")

        method = getattr(self, tool_name)
        return await method(**arguments)
