"""Merge friendship tables into main migration chain

Revision ID: integrate_friendship_tables
Revises: (b1a2b3c4d5e6, create_friendships_tables)
Create Date: 2025-11-08 12:30:00.000000

This migration integrates the standalone friendship tables migration
into the main migration chain to resolve the branching issue.

"""

from typing import Optional

# revision identifiers, used by Alembic.
revision: str = "integrate_friendship_tables"
down_revision: str = (
    "b1a2b3c4d5e6",
    "create_friendships_tables",
)
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Integration point for friendship tables.

    The friendship tables are already created by the create_friendships_tables
    migration, so this migration serves as a merge point to integrate the
    friendship branch back into the main migration chain.

    This ensures future migrations will be based on a single linear history.
    """


def downgrade() -> None:
    """Remove the integration point.

    This would revert to having separate migration branches.
    """
