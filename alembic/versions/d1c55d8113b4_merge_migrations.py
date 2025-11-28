"""merge migrations

Revision ID: d1c55d8113b4
Revises: a027e3b9e6eb, migrate_arrays_to_json_v1
Create Date: 2025-11-05 11:53:18.660263

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "d1c55d8113b4"
down_revision: str = (
    "a027e3b9e6eb",
    "migrate_arrays_to_json_v1",
)
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
