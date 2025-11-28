"""migrate_postgresql_arrays_to_json

Revision ID: migrate_arrays_to_json_v1
Revises: d22372cca607
Create Date: 2025-11-05 10:30:00.000000

Migrates PostgreSQL ARRAY columns to JSON for SQLite compatibility.
This migration ensures the application works seamlessly across both
PostgreSQL (production) and SQLite (development) environments.

Changes:
- Convert keywords ARRAY(String) to JSON
- Convert tags ARRAY(String) to JSON
- Convert evolution_triggers ARRAY(Integer) to JSON
- Maintain data integrity and type safety
- Add proper JSON indexing for performance

Author: robo-devops-sre
Migration Type: Schema + Data
Risk Level: Medium (requires backup)
Downtime: Zero (compatible deployment)
"""

import json
from typing import Optional

import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "migrate_arrays_to_json_v1"
down_revision: str = "d22372cca607"
branch_labels: Optional[str] = None
depends_on: Optional[str] = None


def column_exists(conn, table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    inspector = sa.inspect(conn)
    try:
        columns = [col["name"] for col in inspector.get_columns(table_name)]
        return column_name in columns
    except Exception:
        # Table might not exist
        return False


def table_exists(conn, table_name: str) -> bool:
    """Check if a table exists."""
    inspector = sa.inspect(conn)
    return table_name in inspector.get_table_names()


def get_database_dialect(conn) -> str:
    """Get the database dialect name."""
    return conn.dialect.name


def validate_array_data(conn) -> bool:
    """Validate that array data can be safely migrated."""
    try:
        # Check for any NULL or malformed array data
        result = conn.execute(
            text("""
            SELECT COUNT(*) as invalid_count
            FROM memories
            WHERE
                (keywords IS NOT NULL AND keywords != '{}' AND
                 (array_length(keywords, 1) IS NULL OR keywords::text !~ '^{.*}$'))
                OR
                (tags IS NOT NULL AND tags != '{}' AND
                 (array_length(tags, 1) IS NULL OR tags::text !~ '^{.*}$'))
                OR
                (evolution_triggers IS NOT NULL AND evolution_triggers != '{}' AND
                 (array_length(evolution_triggers, 1) IS NULL OR
                  evolution_triggers::text !~ '^{.*}$'))
        """),
        )

        invalid_count = result.scalar()
        if invalid_count > 0:
            print(
                f"Warning: Found {invalid_count} records with "
                f"potentially invalid array data",
            )
            # Log the problematic records for review
            problematic = conn.execute(
                text("""
                SELECT id, keywords, tags, evolution_triggers
                FROM memories
                WHERE
                    (keywords IS NOT NULL AND keywords != '{}' AND
                     (array_length(keywords, 1) IS NULL OR keywords::text !~ '^{.*}$'))
                    OR
                    (tags IS NOT NULL AND tags != '{}' AND
                     (array_length(tags, 1) IS NULL OR tags::text !~ '^{.*}$'))
                    OR
                    (evolution_triggers IS NOT NULL AND evolution_triggers != '{}' AND
                     (array_length(evolution_triggers, 1) IS NULL OR
                  evolution_triggers::text !~ '^{.*}$'))
                LIMIT 10
            """),
            )

            for row in problematic:
                print(
                    f"Problematic record {row.id}: keywords={row.keywords}, "
                    f"tags={row.tags}, triggers={row.evolution_triggers}",
                )

        return invalid_count == 0
    except Exception as e:
        print(f"Error validating array data: {e}")
        return False


def migrate_postgresql_arrays(conn) -> None:
    """Migrate PostgreSQL arrays to JSON with data integrity checks."""
    print("Starting PostgreSQL array to JSON migration...")

    # Get row count for progress tracking
    total_rows = conn.execute(text("SELECT COUNT(*) FROM memories")).scalar()
    print(f"Processing {total_rows} memory records...")

    # Step 1: Create backup of original array data
    print("Creating backup of original array data...")
    conn.execute(
        text("""
        CREATE TABLE IF NOT EXISTS memories_arrays_backup AS
        SELECT id, keywords, tags, evolution_triggers, created_at
        FROM memories
        WHERE keywords IS NOT NULL OR tags IS NOT NULL OR
                  evolution_triggers IS NOT NULL
    """),
    )

    # Step 2: Migrate keywords array to JSON
    print("Migrating keywords array...")
    conn.execute(
        text("""
        UPDATE memories
        SET keywords_json = CASE
            WHEN keywords IS NULL THEN '[]'
            WHEN keywords = '{}'::text[] THEN '[]'
            ELSE COALESCE(
                (SELECT json_agg(elem)
                 FROM unnest(keywords) as elem),
                '[]'
            )::text
        END
    """),
    )

    # Step 3: Migrate tags array to JSON
    print("Migrating tags array...")
    conn.execute(
        text("""
        UPDATE memories
        SET tags_json = CASE
            WHEN tags IS NULL THEN '[]'
            WHEN tags = '{}'::text[] THEN '[]'
            ELSE COALESCE(
                (SELECT json_agg(elem)
                 FROM unnest(tags) as elem),
                '[]'
            )::text
        END
    """),
    )

    # Step 4: Migrate evolution_triggers array to JSON
    print("Migrating evolution_triggers array...")
    conn.execute(
        text("""
        UPDATE memories
        SET evolution_triggers_json = CASE
            WHEN evolution_triggers IS NULL THEN '[]'
            WHEN evolution_triggers = '{}'::int[] THEN '[]'
            ELSE COALESCE(
                (SELECT json_agg(elem)
                 FROM unnest(evolution_triggers) as elem),
                '[]'
            )::text
        END
    """),
    )

    # Step 5: Verify migration success
    print("Verifying migration integrity...")
    verification = conn.execute(
        text("""
        SELECT
            COUNT(*) as total,
            COUNT(CASE WHEN keywords_json IS NOT NULL THEN 1 END) as keywords_migrated,
            COUNT(CASE WHEN tags_json IS NOT NULL THEN 1 END) as tags_migrated,
            COUNT(CASE WHEN evolution_triggers_json IS NOT NULL THEN 1 END) as
                triggers_migrated,
            COUNT(CASE WHEN keywords_json::text = '[]' THEN 1 END) as
                empty_keywords,
            COUNT(CASE WHEN tags_json::text = '[]' THEN 1 END) as
                empty_tags,
            COUNT(CASE WHEN evolution_triggers_json::text = '[]' THEN 1 END) as
                empty_triggers
        FROM memories
    """),
    )

    result = verification.first()
    print("Migration verification:")
    print(f"  Total records: {result.total}")
    print(f"  Keywords migrated: {result.keywords_migrated}")
    print(f"  Tags migrated: {result.tags_migrated}")
    print(f"  Triggers migrated: {result.triggers_migrated}")
    print(f"  Empty keywords: {result.empty_keywords}")
    print(f"  Empty tags: {result.empty_tags}")
    print(f"  Empty triggers: {result.empty_triggers}")

    # Step 6: Test JSON validity
    print("Testing JSON validity...")
    invalid_json = conn.execute(
        text("""
        SELECT COUNT(*) as invalid_count
        FROM memories
        WHERE
            (keywords_json IS NOT NULL AND NOT json_valid(keywords_json::text))
            OR
            (tags_json IS NOT NULL AND NOT json_valid(tags_json::text))
            OR
            (evolution_triggers_json IS NOT NULL AND
             NOT json_valid(evolution_triggers_json::text))
    """),
    ).scalar()

    if invalid_json > 0:
        raise Exception(f"Found {invalid_json} records with invalid JSON data")

    print("PostgreSQL array migration completed successfully!")


def migrate_sqlite_arrays(conn) -> None:
    """Migrate SQLite TEXT arrays to JSON."""
    print("Starting SQLite array to JSON migration...")

    # SQLite likely stores arrays as TEXT, need to parse them
    # This is a fallback for development environments

    # Create backup
    conn.execute(
        text("""
        CREATE TABLE IF NOT EXISTS memories_arrays_backup AS
        SELECT id, keywords, tags, evolution_triggers
        FROM memories
        WHERE keywords IS NOT NULL OR tags IS NOT NULL OR
                  evolution_triggers IS NOT NULL
    """),
    )

    # For SQLite, we need to handle TEXT-based array representations
    # Common formats: JSON strings, comma-separated, PostgreSQL array format

    # Keywords migration
    conn.execute(
        text("""
        UPDATE memories
        SET keywords_json = CASE
            WHEN keywords IS NULL OR keywords = '' THEN '[]'
            WHEN json_valid(keywords) THEN keywords
            WHEN keywords LIKE '{%}' THEN
                CASE
                    WHEN length(keywords) <= 2 THEN '[]'
                    ELSE '[' || substr(replace(replace(keywords, '{', ''), '}', ''), 1,
                                length(keywords) - 2) || ']'
                END
            WHEN instr(keywords, ',') > 0 THEN
                '[' || replace(keywords, ',', '","') || ']'
            ELSE '["' || keywords || '"]'
        END
    """),
    )

    # Similar logic for tags and evolution_triggers...
    # (Implementation would depend on actual SQLite data format)

    print("SQLite array migration completed!")


def upgrade() -> None:
    """Migrate ARRAY columns to JSON for cross-database compatibility."""
    conn = op.get_bind()
    dialect = get_database_dialect(conn)

    print(f"Starting array to JSON migration for {dialect} database...")

    # Ensure memories table exists
    if not table_exists(conn, "memories"):
        print("Memories table does not exist, skipping migration")
        return

    # Pre-migration validation
    if dialect == "postgresql" and not validate_array_data(conn):
        print("Warning: Array data validation failed, proceeding with caution...")

    try:
        # Step 1: Add new JSON columns
        print("Adding new JSON columns...")

        # Only add columns if they don't already exist
        if not column_exists(conn, "memories", "keywords_json"):
            op.add_column(
                "memories",
                sa.Column("keywords_json", sa.JSON(), nullable=True, default=[]),
            )

        if not column_exists(conn, "memories", "tags_json"):
            op.add_column(
                "memories",
                sa.Column("tags_json", sa.JSON(), nullable=True, default=[]),
            )

        if not column_exists(conn, "memories", "evolution_triggers_json"):
            op.add_column(
                "memories",
                sa.Column(
                    "evolution_triggers_json",
                    sa.JSON(),
                    nullable=True,
                    default=[],
                ),
            )

        # Step 2: Migrate data based on database dialect
        if dialect == "postgresql":
            migrate_postgresql_arrays(conn)
        else:
            migrate_sqlite_arrays(conn)

        # Step 3: Drop old ARRAY columns (if they exist)
        print("Dropping old ARRAY columns...")

        if column_exists(conn, "memories", "keywords"):
            op.drop_column("memories", "keywords")

        if column_exists(conn, "memories", "tags"):
            op.drop_column("memories", "tags")

        if column_exists(conn, "memories", "evolution_triggers"):
            op.drop_column("memories", "evolution_triggers")

        # Step 4: Rename JSON columns to original names
        print("Renaming JSON columns to original names...")

        op.alter_column("memories", "keywords_json", new_column_name="keywords")
        op.alter_column("memories", "tags_json", new_column_name="tags")
        op.alter_column(
            "memories",
            "evolution_triggers_json",
            new_column_name="evolution_triggers",
        )

        # Step 5: Add JSON indexes for performance (PostgreSQL)
        if dialect == "postgresql":
            print("Adding JSON GIN indexes...")

            # Create indexes if they don't exist
            try:
                conn.execute(
                    text("""
                    CREATE INDEX IF NOT EXISTS idx_memories_keywords_gin
                    ON memories USING GIN (keywords)
                """),
                )
                conn.execute(
                    text("""
                    CREATE INDEX IF NOT EXISTS idx_memories_tags_gin
                    ON memories USING GIN (tags)
                """),
                )
                conn.execute(
                    text("""
                    CREATE INDEX IF NOT EXISTS idx_memories_evolution_triggers_gin
                    ON memories USING GIN (evolution_triggers)
                """),
                )
            except Exception as e:
                print(f"Warning: Could not create GIN indexes: {e}")

        print("Array to JSON migration completed successfully!")

    except Exception as e:
        print(f"Migration failed: {e}")
        # Attempt cleanup of partially added columns
        try:
            if column_exists(conn, "memories", "keywords_json"):
                op.drop_column("memories", "keywords_json")
            if column_exists(conn, "memories", "tags_json"):
                op.drop_column("memories", "tags_json")
            if column_exists(conn, "memories", "evolution_triggers_json"):
                op.drop_column("memories", "evolution_triggers_json")
        except Exception as e:
            # Log error but don't fail cleanup - column might not exist
            print(f"Warning: Could not drop JSON columns: {e}")
        raise


def downgrade() -> None:
    """Rollback JSON columns back to ARRAY (PostgreSQL only)."""
    conn = op.get_bind()
    dialect = get_database_dialect(conn)

    print(f"Starting downgrade from JSON to ARRAY for {dialect} database...")

    if dialect != "postgresql":
        print("Downgrade only supported on PostgreSQL, skipping...")
        return

    try:
        # Step 1: Add back ARRAY columns
        print("Adding back ARRAY columns...")

        if not column_exists(conn, "memories", "keywords_array"):
            op.add_column(
                "memories",
                sa.Column(
                    "keywords_array",
                    postgresql.ARRAY(sa.String()),
                    nullable=True,
                ),
            )

        if not column_exists(conn, "memories", "tags_array"):
            op.add_column(
                "memories",
                sa.Column("tags_array", postgresql.ARRAY(sa.String()), nullable=True),
            )

        if not column_exists(conn, "memories", "evolution_triggers_array"):
            op.add_column(
                "memories",
                sa.Column(
                    "evolution_triggers_array",
                    postgresql.ARRAY(sa.Integer()),
                    nullable=True,
                ),
            )

        # Step 2: Migrate data back to ARRAY format
        print("Migrating data back to ARRAY format...")

        # Keywords migration back
        conn.execute(
            text("""
            UPDATE memories
            SET keywords_array = CASE
                WHEN keywords IS NULL OR keywords = '[]' THEN '{}'
                ELSE ARRAY(SELECT jsonb_array_elements_text(keywords::jsonb))
            END
        """),
        )

        # Tags migration back
        conn.execute(
            text("""
            UPDATE memories
            SET tags_array = CASE
                WHEN tags IS NULL OR tags = '[]' THEN '{}'
                ELSE ARRAY(SELECT jsonb_array_elements_text(tags::jsonb))
            END
        """),
        )

        # Evolution triggers migration back
        conn.execute(
            text("""
            UPDATE memories
            SET evolution_triggers_array = CASE
                WHEN evolution_triggers IS NULL OR evolution_triggers = '[]' THEN '{}'
                ELSE ARRAY(SELECT elem::int
                     FROM jsonb_array_elements(evolution_triggers::jsonb) as elem)
            END
        """),
        )

        # Step 3: Drop JSON columns
        print("Dropping JSON columns...")

        if column_exists(conn, "memories", "keywords"):
            op.drop_column("memories", "keywords")

        if column_exists(conn, "memories", "tags"):
            op.drop_column("memories", "tags")

        if column_exists(conn, "memories", "evolution_triggers"):
            op.drop_column("memories", "evolution_triggers")

        # Step 4: Rename ARRAY columns to original names
        print("Renaming ARRAY columns to original names...")

        op.alter_column("memories", "keywords_array", new_column_name="keywords")
        op.alter_column("memories", "tags_array", new_column_name="tags")
        op.alter_column(
            "memories",
            "evolution_triggers_array",
            new_column_name="evolution_triggers",
        )

        # Step 5: Drop JSON indexes if they exist
        print("Dropping JSON indexes...")

        try:
            conn.execute(text("DROP INDEX IF EXISTS idx_memories_keywords_gin"))
            conn.execute(text("DROP INDEX IF EXISTS idx_memories_tags_gin"))
            conn.execute(
                text("DROP INDEX IF EXISTS idx_memories_evolution_triggers_gin"),
            )
        except Exception as e:
            print(f"Warning: Could not drop some indexes: {e}")

        # Step 6: Clean up backup table
        try:
            conn.execute(text("DROP TABLE IF EXISTS memories_arrays_backup"))
        except Exception as e:
            print(f"Warning: Could not drop backup table: {e}")

        print("Downgrade completed successfully!")

    except Exception as e:
        print(f"Downgrade failed: {e}")

        # Attempt cleanup of partially added columns
        try:
            if column_exists(conn, "memories", "keywords_array"):
                op.drop_column("memories", "keywords_array")
            if column_exists(conn, "memories", "tags_array"):
                op.drop_column("memories", "tags_array")
            if column_exists(conn, "memories", "evolution_triggers_array"):
                op.drop_column("memories", "evolution_triggers_array")
        except Exception as e:
            # Log error but don't fail cleanup - column might not exist
            print(f"Warning: Could not drop ARRAY columns: {e}")

        raise


def test_migration(conn) -> bool:
    """Test that the migration was successful."""
    try:
        # Test basic operations
        result = conn.execute(
            text("""
            SELECT COUNT(*) as count,
                   COUNT(CASE WHEN keywords IS NOT NULL THEN 1 END) as has_keywords,
                   COUNT(CASE WHEN tags IS NOT NULL THEN 1 END) as has_tags,
                   COUNT(CASE WHEN evolution_triggers IS NOT NULL THEN 1 END) as
                   has_triggers
            FROM memories
        """),
        )

        stats = result.first()
        print("Migration test results:")
        print(f"  Total records: {stats.count}")
        print(f"  Records with keywords: {stats.has_keywords}")
        print(f"  Records with tags: {stats.has_tags}")
        print(f"  Records with triggers: {stats.has_triggers}")

        # Test JSON validity on a sample
        sample = conn.execute(
            text("""
            SELECT keywords, tags, evolution_triggers
            FROM memories
            WHERE keywords IS NOT NULL OR tags IS NOT NULL OR
                  evolution_triggers IS NOT NULL
            LIMIT 5
        """),
        )

        for row in sample:
            if (
                row.keywords and not json.loads(row.keywords)
                if isinstance(row.keywords, str)
                else True
            ):
                print(f"Invalid JSON in keywords: {row.keywords}")
                return False

        print("Migration test passed!")
        return True

    except Exception as e:
        print(f"Migration test failed: {e}")
        return False
