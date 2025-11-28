"""Fix messages table to use proper SQLite AUTOINCREMENT

Revision ID: e78f60b02d74
Revises: 8874ac469492
Create Date: 2025-11-21 09:01:12.744242

"""

from collections.abc import Sequence
from typing import Union

# revision identifiers, used by Alembic.
revision: str = "e78f60b02d74"
down_revision: Union[str, Sequence[str], None] = "8874ac469492"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
