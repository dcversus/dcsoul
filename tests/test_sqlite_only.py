"""Test to ensure all database types are SQLite compatible."""

import pytest

from src.core.models import Base


def is_postgres_only(t):
    """Check if a type is PostgreSQL-specific."""
    # Check for PostgreSQL-specific dialect types
    return (
        getattr(t, "__module__", "").startswith("sqlalchemy.dialects.postgresql")
        or "postgresql" in str(type(t)).lower()
        or
        # Specific PostgreSQL types to check
        any(
            pg_type in str(type(t)).lower()
            for pg_type in [
                "jsonb",
                "hstore",
                "array",
                "uuid",
                "cidr",
                "inet",
                "macaddr",
                "tsvector",
                "tsquery",
                "interval",
                "numeric",
                "bigserial",
            ]
        )
    )


def test_no_postgres_only_types():
    """Ensure no PostgreSQL-only types are used in the models."""
    bad = []
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            col_type = type(col.type)
            # Check the type itself
            if is_postgres_only(col_type):
                bad.append(f"{table.name}.{col.name}: {col_type.__name__}")
            # Check if it's an ARRAY type (PostgreSQL specific)
            elif hasattr(col.type, "item_type") and is_postgres_only(
                type(col.type.item_type)
            ):
                bad.append(
                    f"{table.name}.{col.name}: ARRAY of {type(col.type.item_type).__name__}"
                )

    assert not bad, "Found PostgreSQL-only column types:\n" + "\n".join(bad)


def test_all_tables_can_be_created_on_sqlite():
    """Test that all tables can be created on SQLite without errors."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    # Create an in-memory SQLite database
    engine = create_engine("sqlite:///:memory:")

    # This should raise no errors if all types are SQLite compatible
    try:
        Base.metadata.create_all(engine)
    except Exception as e:
        pytest.fail(f"Failed to create tables on SQLite: {e}")

    # Test that we can also use the database
    Session = sessionmaker(bind=engine)
    session = Session()
    session.close()
