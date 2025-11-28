"""Create robo-friendship and rumors tables

Revision ID: create_robo_friendship_tables
Revises: b1a2b3c4d5e6
Create Date: 2024-01-XX 00:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "create_robo_friendship_tables"
down_revision = "b1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create robo_friendships table
    op.create_table(
        "robo_friendships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("room_id", sa.String(length=255), nullable=False),
        sa.Column("platform", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("shared_room", sa.Boolean(), nullable=True),
        sa.Column("last_summary", sa.Text(), nullable=True),
        sa.Column("agent_vad_reaction", sa.Text(), nullable=True),
        sa.Column("block_reason", sa.Text(), nullable=True),
        sa.Column("signature_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("base_url"),
        sa.Index("idx_robo_friendships_status_created", "status", "created_at"),
        sa.Index("idx_robo_friendships_platform_status", "platform", "status"),
        sa.Index("idx_robo_friendships_last_sync", "last_sync_at"),
        sa.Index("ix_robo_friendships_id", "id"),
        sa.Index("ix_robo_friendships_name", "name"),
        sa.Index("ix_robo_friendships_room_id", "room_id"),
        sa.Index("ix_robo_friendships_signature_hash", "signature_hash"),
    )

    # Create robo_friendship_rumors table
    op.create_table(
        "robo_friendship_rumors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("friendship_id", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.String(length=255), nullable=False),
        sa.Column("room_name", sa.String(length=255), nullable=False),
        sa.Column("platform", sa.String(length=20), nullable=False),
        sa.Column("last_summary", sa.Text(), nullable=False),
        sa.Column("agent_vad_reaction", sa.Text(), nullable=False),
        sa.Column("shared_room", sa.Boolean(), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["friendship_id"],
            ["robo_friendships.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("idx_rumors_friendship_timestamp", "friendship_id", "timestamp"),
        sa.Index("idx_rumors_room_platform", "room_id", "platform"),
        sa.Index("ix_robo_friendship_rumors_id", "id"),
        sa.Index("ix_robo_friendship_rumors_room_id", "room_id"),
        sa.Index("ix_robo_friendship_rumors_timestamp", "timestamp"),
    )

    # Create account_link_requests table
    op.create_table(
        "account_link_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("source_platform", sa.String(length=20), nullable=False),
        sa.Column("target_platform", sa.String(length=20), nullable=False),
        sa.Column("target_user_id", sa.BigInteger(), nullable=True),
        sa.Column("pin_code", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pin_code"),
        sa.Index("idx_account_link_expires", "expires_at"),
        sa.Index("idx_account_link_pin_status", "pin_code", "status"),
        sa.Index("idx_account_link_user_status", "user_id", "status"),
        sa.Index("ix_account_link_requests_id", "id"),
        sa.Index("ix_account_link_requests_pin_code", "pin_code"),
        sa.Index("ix_account_link_requests_user_id", "user_id"),
    )

    # Create linked_accounts table
    op.create_table(
        "linked_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("platform", sa.String(length=20), nullable=False),
        sa.Column("platform_user_id", sa.String(length=255), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column("link_request_id", sa.Integer(), nullable=True),
        sa.Column("linked_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["link_request_id"],
            ["account_link_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("idx_linked_accounts_active", "user_id", "is_active"),
        sa.Index("idx_linked_accounts_platform_user", "platform", "platform_user_id"),
        sa.Index("idx_linked_accounts_primary", "user_id", "is_primary"),
        sa.Index("ix_linked_accounts_id", "id"),
        sa.Index("ix_linked_accounts_user_id", "user_id"),
        sa.UniqueConstraint(
            "user_id",
            "platform",
            "platform_user_id",
            name="uq_linked_account_user_platform",
        ),
    )

    # Create robo_friendship_events table
    op.create_table(
        "robo_friendship_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("friendship_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("processed", sa.Boolean(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["friendship_id"],
            ["robo_friendships.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("idx_events_friendship_type", "friendship_id", "event_type"),
        sa.Index("idx_events_processed", "processed", "created_at"),
        sa.Index("idx_events_type_created", "event_type", "created_at"),
        sa.Index("ix_robo_friendship_events_id", "id"),
        sa.Index("ix_robo_friendship_events_event_type", "event_type"),
    )

    # Create robo_friendship_stats table
    op.create_table(
        "robo_friendship_stats",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("total_friends", sa.Integer(), nullable=True),
        sa.Column("active_friends", sa.Integer(), nullable=True),
        sa.Column("blocked_friends", sa.Integer(), nullable=True),
        sa.Column("pending_friends", sa.Integer(), nullable=True),
        sa.Column("total_rumors", sa.Integer(), nullable=True),
        sa.Column("processed_events", sa.Integer(), nullable=True),
        sa.Column("failed_events", sa.Integer(), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.Column("next_sync_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("ix_robo_friendship_stats_id", "id"),
    )


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("robo_friendship_stats")
    op.drop_table("robo_friendship_events")
    op.drop_table("linked_accounts")
    op.drop_table("account_link_requests")
    op.drop_table("robo_friendship_rumors")
    op.drop_table("robo_friendships")
