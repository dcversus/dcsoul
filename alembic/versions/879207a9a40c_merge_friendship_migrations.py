"""merge friendship migrations

Revision ID: 879207a9a40c
Revises: create_robo_friendship_tables, integrate_friendship_tables
Create Date: 2025-11-13 00:15:18.210697

"""

from collections.abc import Sequence
from typing import Union

# revision identifiers, used by Alembic.
revision: str = "879207a9a40c"
down_revision: Union[str, Sequence[str]] = (
    "create_robo_friendship_tables",
    "integrate_friendship_tables",
)
branch_labels: Union[str, Sequence[str]] = None
depends_on: Union[str, Sequence[str]] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
