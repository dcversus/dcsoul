"""Chat Summary model for storing conversation summaries."""

from datetime import datetime
from typing import Union

from sqlalchemy import BigInteger, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.services.database import Base


class ChatSummary(Base):
    """Chat Summary model - stores automatic conversation summaries."""

    __tablename__ = "chat_summaries"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Chat identifier
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)

    # Summary content
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)

    # Metadata about the summary period
    messages_count: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Summary generation details
    generated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(), nullable=False
    )
    llm_model: Mapped[str] = mapped_column(
        String(50), default="gpt-4o-mini", nullable=False
    )

    # Summary quality metrics
    confidence_score: Mapped[Union[float, None]] = mapped_column(
        Float, nullable=True
    )  # 0.0 to 1.0
    token_count: Mapped[Union[int, None]] = mapped_column(Integer, nullable=True)

    # Relationships and indexing
    sequence_number: Mapped[int] = mapped_column(
        Integer, nullable=False
    )  # For ordering

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"<ChatSummary(id={self.id}, chat_id={self.chat_id}, "
            f"messages={self.messages_count}, generated={self.generated_at})>"
        )

    @property
    def summary_preview(self) -> str:
        """Get a preview of the summary for debugging."""
        if len(self.summary_text) <= 100:
            return self.summary_text
        return self.summary_text[:100] + "..."

    @property
    def period_duration(self) -> float:
        """Get the duration of the summary period in hours."""
        return (self.period_end - self.period_start).total_seconds() / 3600

    @property
    def age_hours(self) -> float:
        """Get the age of the summary in hours."""
        return (datetime.now() - self.generated_at).total_seconds() / 3600

    def to_dict(self) -> dict:
        """Convert summary to dictionary for serialization."""
        return {
            "id": self.id,
            "chat_id": self.chat_id,
            "summary_text": self.summary_text,
            "messages_count": self.messages_count,
            "period_start": self.period_start.isoformat()
            if self.period_start
            else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "generated_at": self.generated_at.isoformat()
            if self.generated_at
            else None,
            "llm_model": self.llm_model,
            "confidence_score": self.confidence_score,
            "token_count": self.token_count,
            "sequence_number": self.sequence_number,
        }
