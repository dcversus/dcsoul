"""
Friend Module
============

User friendship management system for social features.
Implements PRP-019 Friends System functionality.
"""

from .model import FriendRequest, Friendship, FriendshipStatus
from .service import FriendService, get_friend_service

__all__ = [
    "FriendRequest",
    "FriendService",
    "Friendship",
    "FriendshipStatus",
    "get_friend_service",
]
