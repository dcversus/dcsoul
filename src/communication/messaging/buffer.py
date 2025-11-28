"""Chat Buffer service for handling bulk message processing across multiple chats."""

import asyncio
import logging
import os
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.core.types.multichat_types import (
    BufferedMessage as TypedBufferedMessage,
)
from src.core.types.multichat_types import (
    ChatBufferConfig,
    ChatType,
    GlobalChatStatus,
)
from src.core.types.multichat_types import (
    ChatSummary as TypedChatSummary,
)

from src.core.services.llm_service import LLMService

logger = logging.getLogger(__name__)


# For Python 3.9 compatibility


@dataclass
class BufferedMessage:
    """Represents a message in the buffer. @deprecated: Use TypedBufferedMessage from multichat_types"""

    id: int
    user_id: int
    chat_id: int
    message_id: int
    text: str
    message_type: str
    language: Optional[str] = None
    timestamp: Optional[datetime] = None
    username: Optional[str] = None
    first_name: Optional[str] = None
    chat_type: Optional[ChatType] = None
    is_admin: bool = False
    is_mention: bool = False
    processed: bool = False

    def to_typed_dict(self) -> TypedBufferedMessage:
        """Convert to TypedDict for type safety."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "chat_id": self.chat_id,
            "message_id": self.message_id,
            "text": self.text,
            "message_type": self.message_type,
            "language": self.language,
            "timestamp": self.timestamp or datetime.now(timezone.utc),
            "username": self.username,
            "first_name": self.first_name,
            "chat_type": self.chat_type.value if self.chat_type else "group",
            "is_admin": self.is_admin,
            "is_mention": self.is_mention,
            "processed": self.processed,
        }


@dataclass
class ChatSummary:
    """Summary of a chat's current state. @deprecated: Use TypedChatSummary from multichat_types"""

    chat_id: int
    chat_title: str
    chat_type: ChatType
    message_count: int
    last_activity: datetime
    active_users: set[int]  # Keep as set for internal use
    admin_present: bool
    buffer_size: int
    needs_processing: bool = False
    last_summary: Optional[str] = None

    def to_typed_dict(self) -> TypedChatSummary:
        """Convert to TypedDict for type safety."""
        return {
            "chat_id": self.chat_id,
            "chat_title": self.chat_title,
            "chat_type": self.chat_type.value,
            "message_count": self.message_count,
            "last_activity": self.last_activity,
            "active_users": list(self.active_users),
            "admin_present": self.admin_present,
            "buffer_size": self.buffer_size,
            "needs_processing": self.needs_processing,
            "last_summary": self.last_summary,
        }


class ChatBuffer:
    """Manages message buffering for bulk processing across multiple chats."""

    def __init__(self, config: Optional[ChatBufferConfig] = None) -> None:
        # Configuration with defaults
        if config:
            self.buffer_size = config["buffer_size"]
            self.max_buffer_age = timedelta(seconds=config["max_buffer_age"])
        else:
            self.buffer_size = 100  # Messages per chat before triggering processing
            self.max_buffer_age = timedelta(
                minutes=30
            )  # Max age before forced processing

        self.llm_service = LLMService()

        # Per-chat message buffers - using proper type annotations
        self.chat_buffers: dict[int, deque[BufferedMessage]] = defaultdict(
            lambda: deque(maxlen=200)
        )

        # Chat summaries for context - using legacy dataclass for compatibility
        self.chat_summaries: dict[int, ChatSummary] = {}

        # Global statistics
        self.total_messages_processed: int = 0
        self.chats_active: set[int] = set()

        # Processing flags
        self._processing_lock: Optional[asyncio.Lock] = None
        self._chat_processing: set[int] = set()

    @property
    def processing_lock(self) -> Optional[asyncio.Lock]:
        """Get or create the processing lock lazily."""
        if self._processing_lock is None:
            try:
                self._processing_lock = asyncio.Lock()
            except RuntimeError:
                # No event loop - create a dummy lock for sync access
                self._processing_lock = None
        return self._processing_lock

    async def add_message(
        self,
        user_id: int,
        chat_id: int,
        message_id: int,
        text: str,
        message_type: str = "text",
        language: Optional[str] = None,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        chat_type: str = "group",
        is_mention: bool = False,
    ) -> bool:
        """Add a message to the buffer and check if processing should be triggered."""

        # Check if user is admin
        admin_ids = [
            int(id.strip())
            for id in os.getenv("ADMIN_IDS", "").split(",")
            if id.strip()
        ]
        is_admin = user_id in admin_ids

        # Create buffered message
        buffered_msg = BufferedMessage(
            id=message_id,
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            message_type=message_type,
            language=language,
            timestamp=datetime.now(timezone.utc),
            username=username,
            first_name=first_name,
            chat_type=ChatType(chat_type),
            is_admin=is_admin,
            is_mention=is_mention,
        )

        # Add to chat buffer
        self.chat_buffers[chat_id].append(buffered_msg)
        self.chats_active.add(chat_id)
        self.total_messages_processed += 1

        # Update chat summary
        await self._update_chat_summary(chat_id, buffered_msg)

        # Check if processing should be triggered
        should_process = await self._should_process_chat(chat_id)

        if should_process:
            await self._trigger_memory_implicator(chat_id)

        return True  # Message was successfully added to buffer

    async def _update_chat_summary(
        self, chat_id: int, message: BufferedMessage
    ) -> None:
        """Update the summary for a specific chat."""

        if chat_id not in self.chat_summaries:
            self.chat_summaries[chat_id] = ChatSummary(
                chat_id=chat_id,
                chat_title=message.chat_type.value,
                chat_type=message.chat_type,
                message_count=0,
                last_activity=message.timestamp,
                active_users=set(),
                admin_present=message.is_admin,
                buffer_size=0,
            )

        summary = self.chat_summaries[chat_id]
        summary.message_count += 1
        summary.last_activity = message.timestamp
        summary.active_users.add(message.user_id)
        summary.buffer_size = len(self.chat_buffers[chat_id])

        if message.is_admin:
            summary.admin_present = True

        # Mark as needing processing if buffer is getting full
        summary.needs_processing = summary.buffer_size >= self.buffer_size

    async def _should_process_chat(self, chat_id: int) -> bool:
        """Determine if a chat should be processed based on various conditions."""

        buffer = self.chat_buffers[chat_id]
        summary = self.chat_summaries.get(chat_id)

        if not summary:
            return False

        # Trigger conditions
        conditions = [
            len(buffer) >= self.buffer_size,  # Buffer full
            (datetime.now(timezone.utc) - summary.last_activity)
            > self.max_buffer_age,  # Too old
            summary.admin_present
            and len(buffer) >= 20,  # Admin in chat with decent buffer
        ]

        return any(conditions)

    async def _trigger_memory_implicator(self, chat_id: int) -> None:
        """Trigger memory implicator for a specific chat."""

        if chat_id in self._chat_processing:
            return  # Already processing

        if self.processing_lock is not None:
            async with self.processing_lock:
                if chat_id not in self._chat_processing:
                    self._chat_processing.add(chat_id)
                    # Schedule processing in background
                    task = asyncio.create_task(self._process_chat_buffer(chat_id))
                    # Store reference to prevent task from being garbage collected
                    setattr(self, f"_processing_task_{chat_id}", task)
        else:
            # No lock available, process directly (test environment)
            if chat_id not in self._chat_processing:
                self._chat_processing.add(chat_id)
                # Schedule processing in background
                task = asyncio.create_task(self._process_chat_buffer(chat_id))
                # Store reference to prevent task from being garbage collected
                setattr(self, f"_processing_task_{chat_id}", task)

    async def _process_chat_buffer(self, chat_id: int) -> None:
        """Process a chat's message buffer through memory implicator."""

        try:
            buffer = self.chat_buffers[chat_id]
            if not buffer:
                return

            # Get messages to process
            messages_to_process = list(buffer)

            # Mark as being processed
            for msg in messages_to_process:
                msg.processed = True

            logger.info(
                f"Processing {len(messages_to_process)} messages for chat {chat_id}"
            )

            # Import here to avoid circular imports
            from src.core.services.memory_implicator import MemoryImplicator

            implicator = MemoryImplicator()
            await implicator.process_messages(messages_to_process)

            # Update chat summary
            summary = self.chat_summaries.get(chat_id)
            if summary:
                summary.needs_processing = False
                summary.last_summary = await self._generate_chat_summary(
                    messages_to_process
                )

            # Clear processed messages from buffer (keep recent ones for context)
            messages_to_keep = len(buffer) // 3  # Keep 1/3 for context
            while len(buffer) > messages_to_keep:
                buffer.popleft()

        except Exception as e:
            logger.error(f"Error processing chat buffer for {chat_id}: {e}")
        finally:
            self._chat_processing.discard(chat_id)
            # Clean up task reference
            task_attr = f"_processing_task_{chat_id}"
            if hasattr(self, task_attr):
                delattr(self, task_attr)

    async def _generate_chat_summary(self, messages: list[BufferedMessage]) -> str:
        """Generate a summary of recent messages for chat context."""

        if not messages:
            return ""

        # Prepare message context
        message_texts = []
        for msg in messages[-20:]:  # Last 20 messages
            user_name = msg.first_name or msg.username or f"User{msg.user_id}"
            message_texts.append(f"{user_name}: {msg.text[:100]}...")

        context = "\n".join(message_texts)

        # Generate summary using cheap LLM
        prompt = f"""Summarize this chat conversation in 2-3 sentences:

{context}

Focus on:
1. Main topics discussed
2. Key participants
3. Any important events or decisions

Keep it concise and factual."""

        try:
            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",  # Use cheap model for summaries
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150,
                temperature=0.3,
            )

            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error generating chat summary: {e}")
            return f"Chat activity with {len(messages)} messages"

    async def get_chat_context(
        self, chat_id: int, limit: int = 50
    ) -> list[BufferedMessage]:
        """Get recent messages for a chat as context."""

        buffer = self.chat_buffers.get(chat_id, deque())
        return list(buffer)[-limit:]

    async def get_global_status(self) -> GlobalChatStatus:
        """Get global processing status across all chats."""

        total_buffered = sum(len(buffer) for buffer in self.chat_buffers.values())
        active_chats = len(self.chats_active)
        processing_chats = len(self._chat_processing)
        total_chats = len(self.chat_buffers)
        processing_queue_size = processing_chats

        # Count chat types
        chat_breakdown = {}
        for chat_summary in self.chat_summaries.values():
            chat_type = (
                chat_summary.chat_type.value
                if hasattr(chat_summary.chat_type, "value")
                else str(chat_summary.chat_type)
            )
            chat_breakdown[chat_type] = chat_breakdown.get(chat_type, 0) + 1

        # Determine system health
        system_health = "healthy"
        if total_buffered > 1000:
            system_health = "warning"
        if total_buffered > 5000:
            system_health = "critical"

        return GlobalChatStatus(
            {
                "total_buffered": total_buffered,
                "active_chats": active_chats,
                "total_chats": total_chats,
                "processing_queue_size": processing_queue_size,
                "average_buffer_size": total_buffered / max(active_chats, 1),
                "system_health": system_health,
                "last_update": datetime.now(timezone.utc),
                "chat_breakdown": chat_breakdown,
            }
        )

    async def force_process_all(self) -> None:
        """Force process all buffered messages (for shutdown or maintenance)."""

        logger.info("Force processing all buffered messages")

        for chat_id in list(self.chats_active):
            if self.chat_buffers[chat_id]:
                await self._trigger_memory_implicator(chat_id)

        # Wait for all processing to complete
        while self._chat_processing:
            await asyncio.sleep(1)

        logger.info("Force processing completed")


# Global buffer instance - lazy initialization
chat_buffer: Optional[ChatBuffer] = None


def get_chat_buffer() -> ChatBuffer:
    """Get the global chat buffer instance, creating it if needed."""
    global chat_buffer
    if chat_buffer is None:
        chat_buffer = ChatBuffer()
    return chat_buffer
