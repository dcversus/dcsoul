"""merge remaining migrations

Revision ID: 54c28178a6ba
Revises: create_friendships_tables, fix_users_id_autoincrement
Create Date: 2025-11-08 12:23:17.463202

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "54c28178a6ba"
down_revision: str = (
    "create_friendships_tables",
    "fix_users_id_autoincrement",
)
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
