"""add_memories_and_categories_tables

Revision ID: 44578e522386
Revises: 4cc559142096
Create Date: 2025-10-29 12:05:53.379956

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "44578e522386"
down_revision: str = "4cc559142096"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
