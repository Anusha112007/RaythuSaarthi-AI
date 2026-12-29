"""Database engine, session factory, and declarative Base."""

from __future__ import annotations

from collections.abc import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _make_engine(url: str):
    is_sqlite = url.startswith("sqlite")
    kwargs: dict = {"future": True, "pool_pre_ping": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    eng = create_engine(url, **kwargs)
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    return eng


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_voice_session_columns() -> None:
    """Non-destructive schema upgrade for existing local SQLite databases."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    if "voice_sessions" not in insp.get_table_names():
        return
    existing = {col["name"] for col in insp.get_columns("voice_sessions")}
    alters = [
        ("farmer_id", "ALTER TABLE voice_sessions ADD COLUMN farmer_id VARCHAR(36)"),
        ("buyer_id", "ALTER TABLE voice_sessions ADD COLUMN buyer_id VARCHAR(36)"),
        ("active_auction_id", "ALTER TABLE voice_sessions ADD COLUMN active_auction_id VARCHAR(36)"),
        ("workflow_stage", "ALTER TABLE voice_sessions ADD COLUMN workflow_stage VARCHAR(40) DEFAULT 'COLLECTING_CROP_DETAILS'"),
        ("conversation_summary", "ALTER TABLE voice_sessions ADD COLUMN conversation_summary TEXT DEFAULT ''"),
        ("unread_events", "ALTER TABLE voice_sessions ADD COLUMN unread_events JSON DEFAULT '[]'"),
        ("last_activity_at", "ALTER TABLE voice_sessions ADD COLUMN last_activity_at DATETIME"),
    ]
    with engine.begin() as conn:
        for col, sql in alters:
            if col not in existing:
                conn.execute(text(sql))


def init_db() -> None:
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _migrate_voice_session_columns()
