"""merge remaining migrations

Revision ID: 964ecc0aefa9
Revises: d1c55d8113b4
Create Date: 2025-11-05 12:00:32.797789

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "964ecc0aefa9"
down_revision: str = "d1c55d8113b4"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
