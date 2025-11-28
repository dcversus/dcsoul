"""Create friendships tables

Revision ID: create_friendships_tables
Revises:
Create Date: 2025-11-08 12:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "create_friendships_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Create friendships table
    op.create_table(
        "friendships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=False,
            comment="User who initiated friendship",
        ),
        sa.Column(
            "friend_id",
            sa.Integer(),
            nullable=False,
            comment="User who received friendship",
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "accepted",
                "declined",
                "blocked",
                name="friendshipstatus",
            ),
            nullable=False,
            default="pending",
            comment="pending/active/blocked",
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "message",
            sa.Text(),
            nullable=True,
            comment="Optional message with friend request",
        ),
        sa.Column(
            "blocked_reason",
            sa.Text(),
            nullable=True,
            comment="Reason for blocking if status=blocked",
        ),
        sa.PrimaryKeyConstraint("id"),
        comment="Friend relationships between users",
    )

    # Create indexes for friendships
    op.create_index("idx_friendships_user_id", "friendships", ["user_id"])
    op.create_index("idx_friendships_friend_id", "friendships", ["friend_id"])
    op.create_index("idx_friendships_status", "friendships", ["status"])
    op.create_index(
        "idx_friendships_pair",
        "friendships",
        ["user_id", "friend_id"],
        unique=True,
    )
    op.create_index("idx_friendships_created_at", "friendships", ["created_at"])

    # Create friend_requests table for detailed request tracking
    op.create_table(
        "friend_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "from_user_id",
            sa.Integer(),
            nullable=False,
            comment="User sending request",
        ),
        sa.Column(
            "to_user_id",
            sa.Integer(),
            nullable=False,
            comment="User receiving request",
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            default="pending",
            comment="pending/accepted/declined/ignored",
        ),
        sa.Column(
            "message",
            sa.Text(),
            nullable=True,
            comment="Optional message with request",
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column(
            "responded_at",
            sa.DateTime(),
            nullable=True,
            comment="When request was responded to",
        ),
        sa.Column(
            "response_message",
            sa.Text(),
            nullable=True,
            comment="Optional response message",
        ),
        sa.PrimaryKeyConstraint("id"),
        comment="Detailed friend request tracking",
    )

    # Create indexes for friend_requests
    op.create_index("idx_friend_requests_from", "friend_requests", ["from_user_id"])
    op.create_index("idx_friend_requests_to", "friend_requests", ["to_user_id"])
    op.create_index("idx_friend_requests_status", "friend_requests", ["status"])
    op.create_index("idx_friend_requests_created_at", "friend_requests", ["created_at"])


def downgrade():
    # Drop indexes
    op.drop_index("idx_friend_requests_created_at", table_name="friend_requests")
    op.drop_index("idx_friend_requests_status", table_name="friend_requests")
    op.drop_index("idx_friend_requests_to", table_name="friend_requests")
    op.drop_index("idx_friend_requests_from", table_name="friend_requests")

    op.drop_index("idx_friendships_created_at", table_name="friendships")
    op.drop_index("idx_friendships_pair", table_name="friendships")
    op.drop_index("idx_friendships_status", table_name="friendships")
    op.drop_index("idx_friendships_friend_id", table_name="friendships")
    op.drop_index("idx_friendships_user_id", table_name="friendships")

    # Drop tables
    op.drop_table("friend_requests")
    op.drop_table("friendships")

    # Drop enum type
    op.execute("DROP TYPE IF EXISTS friendshipstatus")
