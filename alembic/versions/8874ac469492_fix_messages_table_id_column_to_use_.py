"""Fix messages table id column to use INTEGER instead of BIGINT for autoincrement

Revision ID: 8874ac469492
Revises: 879207a9a40c
Create Date: 2025-11-21 08:59:56.642759

"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8874ac469492"
down_revision: Union[str, Sequence[str], None] = "879207a9a40c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # SQLite doesn't support ALTER COLUMN directly, so we need to recreate the table
    # First, copy existing data to a temporary table
    op.execute("""
        CREATE TABLE messages_backup AS
        SELECT * FROM messages
    """)

    # Drop the original table
    op.drop_table("messages")

    # Recreate the messages table with correct id column (INTEGER not BIGINT)
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("message_type", sa.String(length=50), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_messages_chat_id"), "messages", ["chat_id"], unique=False)
    op.create_index(
        op.f("ix_messages_timestamp"),
        "messages",
        ["timestamp"],
        unique=False,
    )

    # Copy data back from backup
    op.execute("""
        INSERT INTO messages (
            id, user_id, chat_id, message_id, text, message_type, language, timestamp
        )
        SELECT id, user_id, chat_id, message_id, text, message_type, language, timestamp
        FROM messages_backup
    """)

    # Drop the backup table
    op.drop_table("messages_backup")


def downgrade() -> None:
    """Downgrade schema."""
    # Recreate the original table with BIGINT id
    op.execute("""
        CREATE TABLE messages_backup AS
        SELECT * FROM messages
    """)

    op.drop_table("messages")

    op.create_table(
        "messages",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("message_type", sa.String(length=50), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_messages_chat_id"), "messages", ["chat_id"], unique=False)
    op.create_index(
        op.f("ix_messages_timestamp"),
        "messages",
        ["timestamp"],
        unique=False,
    )

    op.execute("""
        INSERT INTO messages (
            id, user_id, chat_id, message_id, text, message_type, language, timestamp
        )
        SELECT id, user_id, chat_id, message_id, text, message_type, language, timestamp
        FROM messages_backup
    """)

    op.drop_table("messages_backup")
