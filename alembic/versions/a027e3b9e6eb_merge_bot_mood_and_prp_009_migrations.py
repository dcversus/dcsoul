"""Merge bot mood and PRP-009 migrations

Revision ID: a027e3b9e6eb
Revises: create_bot_mood_tables, prp009_tool_execution
Create Date: 2025-11-03 14:56:09.219802

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "a027e3b9e6eb"
down_revision: str = (
    "c3f3ebfc3d19",
    "prp009_tool_execution",
)
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
