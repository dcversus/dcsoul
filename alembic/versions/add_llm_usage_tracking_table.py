"""add_llm_usage_tracking_table

Revision ID: f8a9b2c3d4e5
Revises: 8727e5d147a0
Create Date: 2025-11-25 00:00:00.000000

Centralized token tracking for all LLM calls across the application.
Tracks per-module usage, success/failure, and provides foundation for
session and all-time token metrics.
"""

from typing import Optional

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f8a9b2c3d4e5"
down_revision: str = "e78f60b02d74"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Create llm_usage table for centralized token tracking."""
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("service_name", sa.String(length=100), nullable=False),
        sa.Column("method_name", sa.String(length=100), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=50), nullable=False),
        sa.Column(
            "timestamp",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "success", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # Create indexes for efficient queries
    op.create_index(
        "idx_llm_usage_timestamp",
        "llm_usage",
        ["timestamp"],
        unique=False,
    )
    op.create_index(
        "idx_llm_usage_service",
        "llm_usage",
        ["service_name"],
        unique=False,
    )
    op.create_index(
        "idx_llm_usage_success",
        "llm_usage",
        ["success"],
        unique=False,
    )


def downgrade() -> None:
    """Drop llm_usage table and indexes."""
    op.drop_index("idx_llm_usage_success", table_name="llm_usage")
    op.drop_index("idx_llm_usage_service", table_name="llm_usage")
    op.drop_index("idx_llm_usage_timestamp", table_name="llm_usage")
    op.drop_table("llm_usage")
