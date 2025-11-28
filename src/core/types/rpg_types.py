"""Type definitions for RPG functionality."""

from typing import Optional, TypedDict


class ActionData(TypedDict, total=False):
    """Action data for RPG game actions."""

    success: bool
    message: str
    destination: Optional[str]
    character: Optional[str]
    target: Optional[str]
    item: Optional[str]
    description: Optional[str]
    result: Optional[str]
    damage: Optional[int]
    effect: Optional[str]
    location: Optional[str]
    available_locations: Optional[list[str]]
