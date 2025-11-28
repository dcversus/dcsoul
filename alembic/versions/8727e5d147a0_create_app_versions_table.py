"""create_app_versions_table

Revision ID: 8727e5d147a0
Revises: 964ecc0aefa9
Create Date: 2025-11-07 22:53:54.590328

"""

from typing import Optional

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8727e5d147a0"
down_revision: str = "964ecc0aefa9"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create app_versions table
    op.create_table(
        "app_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=50), nullable=True),
        sa.Column("git_commit", sa.String(length=100), nullable=True),
        sa.Column("version_thoughts", sa.Text(), nullable=True),
        sa.Column("changelog_content", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop app_versions table
    op.drop_table("app_versions")
