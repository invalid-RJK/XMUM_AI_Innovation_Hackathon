"""SQLModel engine: SQLite locally, Postgres (DATABASE_URL) when deployed."""

from collections.abc import Iterator

from sqlalchemy import event, inspect, text
from sqlalchemy.pool import NullPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings


def _make_engine():
    if settings.is_sqlite:
        engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 20})

        @event.listens_for(engine, "connect")
        def _enforce_foreign_keys(dbapi_conn, _):  # behave like Postgres, so FK mistakes show up locally
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return engine
    # Serverless functions are short-lived and many run at once: don't hold pooled connections
    # (use the provider's pooled connection string, e.g. Neon's "-pooler" host).
    return create_engine(settings.database_url, poolclass=NullPool, pool_pre_ping=True)


engine = _make_engine()

# Columns added after the first release, so existing local databases keep working: (table, column, DDL type).
_ADDED_COLUMNS = [
    ("course", "source_key", "VARCHAR"),
    ("inquiry", "questions_source", "VARCHAR"),
    ("inquiry", "questions_approved_at", "VARCHAR"),
    ("inquiry", "questions_approved_by", "VARCHAR"),
    ("course", "classes_per_week", "INTEGER NOT NULL DEFAULT 2"),
    ("course", "class_minutes", "INTEGER NOT NULL DEFAULT 90"),
    ("surveyquestion", "part", "VARCHAR NOT NULL DEFAULT 'timetable'"),
]


def create_tables() -> None:
    import app.models  # noqa: F401  (registers tables)

    with engine.begin() as conn:
        _lock_migration(conn)  # new tables too: two instances must not both run CREATE TABLE
        SQLModel.metadata.create_all(conn)
    _add_missing_columns()
    _add_unique_indexes()


_MIGRATION_LOCK = 72_401_015  # any fixed number: one Postgres advisory lock for the startup migration


def _lock_migration(conn) -> None:
    """Several serverless instances can start at once: on Postgres only one migrates at a time
    (the lock lasts until the transaction ends). SQLite runs one local process, so needs none."""
    if not settings.is_sqlite:
        conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _MIGRATION_LOCK})


def _add_unique_indexes() -> None:
    """Guarantees that concurrent requests cannot break (added after the first release, so done here)."""
    with engine.begin() as conn:
        _lock_migration(conn)
        conn.execute(text("DELETE FROM lecturerparticipation WHERE id NOT IN "
                          "(SELECT MIN(id) FROM lecturerparticipation GROUP BY inquiry_id, member_hash)"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_lecturer_once "
                          "ON lecturerparticipation (inquiry_id, member_hash)"))


def _add_missing_columns() -> None:
    added: set[tuple[str, str]] = set()
    with engine.begin() as conn:
        _lock_migration(conn)
        inspector = inspect(conn)  # read after taking the lock, so another instance's columns are seen
        for table, column, ddl in _ADDED_COLUMNS:
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column in existing:
                continue
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            added.add((table, column))
            if table == "course" and "source_path" in existing:
                # Old rows stored an absolute path under data/uploads; the storage key is "uploads/<file name>".
                for code, path in conn.execute(text("SELECT code, source_path FROM course WHERE source_path IS NOT NULL")):
                    key = "uploads/" + path.replace("\\", "/").rsplit("/", 1)[-1]
                    conn.execute(text("UPDATE course SET source_key = :k WHERE code = :c"), {"k": key, "c": code})
        if any(t == "inquiry" and c.startswith("questions_approved") for t, c in added):
            # Backfill once every new column exists: inquiries launched before question approval
            # existed count as approved (their questions were already in use).
            conn.execute(text("UPDATE inquiry SET questions_approved_at = created_at, questions_approved_by = 'migration' "
                              "WHERE launched_at IS NOT NULL AND questions_approved_at IS NULL"))


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
