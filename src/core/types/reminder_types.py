"""Type definitions for reminder functionality."""

from typing import Optional, TypedDict


class ReminderResponse(TypedDict, total=False):
    """Response type for single reminder operations."""

    success: bool
    message: str
    reminder_id: str
    prompt: str
    destination: str
    reminder_time: str
    title: Optional[str]
    description: Optional[str]
    tags: Optional[list]
    status: str
    hours_until: Optional[float]
    error: Optional[str]


class ReminderListResponse(TypedDict):
    """Response type for listing reminders."""

    success: bool
    message: str
    reminders: list[dict]
    total: int


class ReminderCheckResponse(TypedDict, total=False):
    """Response type for checking due reminders."""

    success: bool
    message: str
    triggered_count: int
    triggered_reminders: list[str]
    errors: Optional[list[dict]]
