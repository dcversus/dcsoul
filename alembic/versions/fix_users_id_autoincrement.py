"""fix_users_id_autoincrement

Revision ID: fix_users_id_autoincrement
Revises: 8727e5d147a0
Create Date: 2025-11-07 23:25:00.000000

"""

from typing import Optional

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fix_users_id_autoincrement"
down_revision: str = "8727e5d147a0"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def upgrade() -> None:
    """Fix users table to have proper autoincrement id."""
    # For SQLite, we need to recreate the table to fix the autoincrement issue
    op.execute("""
        CREATE TABLE users_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id BIGINT NOT NULL UNIQUE,
            username VARCHAR(255),
            first_name VARCHAR(255),
            last_name VARCHAR(255),
            is_friend BOOLEAN NOT NULL DEFAULT 0,
            language_code VARCHAR(10),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
    """)

    # Copy data from old table
    op.execute("""
        INSERT INTO users_new (
            id, telegram_id, username, first_name, last_name,
            is_friend, language_code, created_at, updated_at
        )
        SELECT id, telegram_id, username, first_name, last_name,
               is_friend, language_code, created_at, updated_at
        FROM users
    """)

    # Drop old table and rename new one
    op.execute("DROP TABLE users")
    op.execute("ALTER TABLE users_new RENAME TO users")

    # Recreate index
    op.execute("CREATE UNIQUE INDEX ix_users_telegram_id ON users (telegram_id)")


def downgrade() -> None:
    """Revert back to the problematic schema."""
    op.execute("DROP TABLE users")

    # Recreate the problematic schema
    op.execute("""
        CREATE TABLE users (
            id BIGINT NOT NULL,
            telegram_id BIGINT NOT NULL,
            username VARCHAR(255),
            first_name VARCHAR(255),
            last_name VARCHAR(255),
            is_friend BOOLEAN NOT NULL,
            language_code VARCHAR(10),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)

    op.execute("CREATE UNIQUE INDEX ix_users_telegram_id ON users (telegram_id)")
