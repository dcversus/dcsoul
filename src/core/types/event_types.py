"""Type definitions for event functionality."""

from typing import Optional, TypedDict


class EventResponse(TypedDict, total=False):
    """Response type for single event operations."""

    success: bool
    message: str
    event_id: str
    event_type: str
    payload: dict
    status: str
    created_at: str
    updated_at: Optional[str]
    events: list
    total: int


class EventBatchResponse(TypedDict):
    """Response type for batch event operations."""

    success: bool
    message: str
    updated_count: int
    failed_ids: list[str]
