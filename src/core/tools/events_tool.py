"""Events tool for storing and retrieving events with read/unread status.

This tool provides event storage functionality with filtering capabilities
and read/unread status management for event processing workflows."""

import logging
import time
from datetime import datetime
from typing import Union
from uuid import uuid4

from sqlalchemy import and_, asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.event import Event
from src.core.types.event_types import (
    EventBatchResponse,
    EventResponse,
)

logger = logging.getLogger(__name__)


class EventsTool:
    """Tool for event storage and retrieval with read/unread status."""

    def __init__(self, session: AsyncSession, user_id: int) -> None:
        """
        Initialize events tool.

        Args:
            session: SQLAlchemy async session
            user_id: User ID for event ownership
        """
        self.session = session
        self.user_id = user_id

    async def create_event(
        self, event: str, payload: Union[dict, None] = None
    ) -> EventResponse:
        """
        Create a new event with read=False status.

        Args:
            event: Event type/name
            payload: Union JSON payload with event data

        Returns:
            Dictionary with created event information
        """
        try:
            # Generate unique event ID
            event_id = f"evt_{int(time.time())}_{str(uuid4())[:8]}"

            # Create event record
            db_event = Event(
                event_id=event_id,
                user_id=self.user_id,
                event_type=event,
                data=payload or {},
                status="unread",
            )

            self.session.add(db_event)
            await self.session.commit()
            await self.session.refresh(db_event)

            logger.info(f"📅 Events: Created event '{event_id}' of type '{event}'")

            return {
                "success": True,
                "event_id": event_id,
                "event_type": event,
                "payload": payload or {},
                "status": "unread",
                "created_at": db_event.created_at.isoformat(),
                "message": f"Event '{event_id}' created successfully",
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"💥 Events: Error creating event '{event}': {e}")
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to create event '{event}'",
            }

    async def get_events(
        self,
        event_filter: Union[str, None] = None,
        read_status: Union[bool, None] = None,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> EventResponse:
        """
        Retrieve events with filtering options.

        Args:
            event_filter: Filter by event type/name (supports partial match)
            read_status: Filter by read status (True=read, False=unread, None=all)
            limit: Maximum number of events to return
            offset: Number of events to skip
            sort_by: Field to sort by (created_at, event_type)
            sort_order: Sort order (asc, desc)

        Returns:
            Dictionary with filtered events and metadata
        """
        try:
            # Build query
            query = select(Event).where(Event.user_id == self.user_id)

            # Apply filters
            if event_filter:
                query = query.where(Event.event_type.ilike(f"%{event_filter}%"))

            if read_status is not None:
                status = "read" if read_status else "unread"
                query = query.where(Event.status == status)

            # Apply sorting
            if sort_by == "created_at":
                order_column = Event.created_at
            elif sort_by == "event_type":
                order_column = Event.event_type
            else:
                order_column = Event.created_at

            if sort_order.lower() == "asc":
                query = query.order_by(asc(order_column))
            else:
                query = query.order_by(desc(order_column))

            # Apply pagination
            query = query.limit(limit).offset(offset)

            # Execute query
            result = await self.session.execute(query)
            events = result.scalars().all()

            # Get total count for pagination
            count_query = select(Event).where(Event.user_id == self.user_id)
            if event_filter:
                count_query = count_query.where(
                    Event.event_type.ilike(f"%{event_filter}%")
                )
            if read_status is not None:
                status = "read" if read_status else "unread"
                count_query = count_query.where(Event.status == status)

            count_result = await self.session.execute(count_query)
            total_count = len(count_result.scalars().all())

            # Format events
            formatted_events = [
                {
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "payload": event.data,
                    "status": event.status,
                    "created_at": event.created_at.isoformat(),
                    "updated_at": event.updated_at.isoformat()
                    if event.updated_at
                    else None,
                }
                for event in events
            ]

            logger.info(
                f"📅 Events: Retrieved {len(formatted_events)} events (total: {total_count})"
            )

            return {
                "success": True,
                "events": formatted_events,
                "count": len(formatted_events),
                "total_count": total_count,
                "limit": limit,
                "offset": offset,
                "filters": {"event_filter": event_filter, "read_status": read_status},
                "sort": {"sort_by": sort_by, "sort_order": sort_order},
                "message": f"Retrieved {len(formatted_events)} events",
            }

        except Exception as e:
            logger.error(f"💥 Events: Error retrieving events: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to retrieve events",
            }

    async def mark_as_read(
        self, event_ids: Union[str, list[str]]
    ) -> EventBatchResponse:
        """
        Mark events as read.

        Args:
            event_ids: Single event ID or list of event IDs to mark as read

        Returns:
            Dictionary with operation result
        """
        try:
            # Normalize event IDs to list
            if isinstance(event_ids, str):
                event_ids = [event_ids]

            if not event_ids:
                return {
                    "success": False,
                    "error": "No event IDs provided",
                    "message": "At least one event ID is required",
                }

            # Find events
            query = select(Event).where(
                and_(Event.user_id == self.user_id, Event.event_id.in_(event_ids))
            )
            result = await self.session.execute(query)
            events = result.scalars().all()

            if not events:
                return {
                    "success": False,
                    "error": "Events not found",
                    "message": f"None of the provided event IDs were found for user {self.user_id}",
                }

            # Mark as read
            updated_count = 0
            for event in events:
                if event.status != "read":
                    event.status = "read"
                    event.updated_at = datetime.utcnow()
                    updated_count += 1

            await self.session.commit()

            logger.info(f"📅 Events: Marked {updated_count} events as read")

            return {
                "success": True,
                "updated_count": updated_count,
                "requested_count": len(event_ids),
                "found_count": len(events),
                "event_ids": [e.event_id for e in events],
                "message": f"Marked {updated_count} events as read",
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"💥 Events: Error marking events as read: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to mark events as read",
            }

    async def mark_as_unread(
        self, event_ids: Union[str, list[str]]
    ) -> EventBatchResponse:
        """
        Mark events as unread.

        Args:
            event_ids: Single event ID or list of event IDs to mark as unread

        Returns:
            Dictionary with operation result
        """
        try:
            # Normalize event IDs to list
            if isinstance(event_ids, str):
                event_ids = [event_ids]

            if not event_ids:
                return {
                    "success": False,
                    "error": "No event IDs provided",
                    "message": "At least one event ID is required",
                }

            # Find events
            query = select(Event).where(
                and_(Event.user_id == self.user_id, Event.event_id.in_(event_ids))
            )
            result = await self.session.execute(query)
            events = result.scalars().all()

            if not events:
                return {
                    "success": False,
                    "error": "Events not found",
                    "message": f"None of the provided event IDs were found for user {self.user_id}",
                }

            # Mark as unread
            updated_count = 0
            for event in events:
                if event.status != "unread":
                    event.status = "unread"
                    event.updated_at = datetime.utcnow()
                    updated_count += 1

            await self.session.commit()

            logger.info(f"📅 Events: Marked {updated_count} events as unread")

            return {
                "success": True,
                "updated_count": updated_count,
                "requested_count": len(event_ids),
                "found_count": len(events),
                "event_ids": [e.event_id for e in events],
                "message": f"Marked {updated_count} events as unread",
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"💥 Events: Error marking events as unread: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to mark events as unread",
            }

    async def delete_events(
        self, event_ids: Union[str, list[str]]
    ) -> EventBatchResponse:
        """
        Delete events.

        Args:
            event_ids: Single event ID or list of event IDs to delete

        Returns:
            Dictionary with operation result
        """
        try:
            # Normalize event IDs to list
            if isinstance(event_ids, str):
                event_ids = [event_ids]

            if not event_ids:
                return {
                    "success": False,
                    "error": "No event IDs provided",
                    "message": "At least one event ID is required",
                }

            # Find events
            query = select(Event).where(
                and_(Event.user_id == self.user_id, Event.event_id.in_(event_ids))
            )
            result = await self.session.execute(query)
            events = result.scalars().all()

            if not events:
                return {
                    "success": False,
                    "error": "Events not found",
                    "message": f"None of the provided event IDs were found for user {self.user_id}",
                }

            # Delete events
            deleted_count = 0
            for event in events:
                await self.session.delete(event)
                deleted_count += 1

            await self.session.commit()

            logger.info(f"📅 Events: Deleted {deleted_count} events")

            return {
                "success": True,
                "deleted_count": deleted_count,
                "requested_count": len(event_ids),
                "found_count": len(events),
                "event_ids": [e.event_id for e in events],
                "message": f"Deleted {deleted_count} events",
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"💥 Events: Error deleting events: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to delete events",
            }

    async def get_event_stats(self) -> EventResponse:
        """
        Get statistics about events for the user.

        Returns:
            Dictionary with event statistics
        """
        try:
            # Get all events for the user
            query = select(Event).where(Event.user_id == self.user_id)
            result = await self.session.execute(query)
            events = result.scalars().all()

            # Calculate statistics
            total_events = len(events)
            unread_events = len([e for e in events if e.status == "unread"])
            read_events = len([e for e in events if e.status == "read"])

            # Count by event type
            event_types = {}
            for event in events:
                event_types[event.event_type] = event_types.get(event.event_type, 0) + 1

            # Get oldest and newest event dates
            if events:
                dates = [e.created_at for e in events]
                oldest_event = min(dates).isoformat()
                newest_event = max(dates).isoformat()
            else:
                oldest_event = newest_event = None

            logger.info(
                f"📅 Events: Retrieved stats - {total_events} total, {unread_events} unread"
            )

            return {
                "success": True,
                "total_events": total_events,
                "unread_events": unread_events,
                "read_events": read_events,
                "event_types": event_types,
                "oldest_event": oldest_event,
                "newest_event": newest_event,
                "user_id": self.user_id,
                "message": f"Event statistics: {total_events} total, {unread_events} unread",
            }

        except Exception as e:
            logger.error(f"💥 Events: Error getting event stats: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to get event statistics",
            }
