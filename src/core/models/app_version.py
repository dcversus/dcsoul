"""Application version tracking model.

Stores the current application version in the database for reference."""

from datetime import datetime
from typing import Union

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.services.database import Base


class AppVersion(Base):
    """Track application version in the database.

    This table stores the current application version and related metadata.
    It's updated when version_thoughts are generated to track which version
    the database is currently running.
    """

    __tablename__ = "app_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Version information
    version: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # e.g., "0.5.0"

    # Git commit information
    git_commit: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True
    )  # Full git commit hash

    # Version thoughts content
    version_thoughts: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True
    )  # LLM-generated thoughts about this version

    # Metadata
    changelog_content: Mapped[Union[str, None]] = mapped_column(
        Text, nullable=True
    )  # Changelog content used for generating thoughts

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )

    updated_at: Mapped[Union[datetime, None]] = mapped_column(
        DateTime, onupdate=datetime.now, nullable=True
    )

    def __repr__(self) -> str:
        commit_short = self.git_commit[:7] if self.git_commit else None
        return (
            f"<AppVersion(id={self.id}, version={self.version}, commit={commit_short})>"
        )
