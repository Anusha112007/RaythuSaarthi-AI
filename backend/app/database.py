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
    tables = set(insp.get_table_names())

    migrations: dict[str, list[tuple[str, str]]] = {
        "voice_sessions": [
            ("farmer_id", "ALTER TABLE voice_sessions ADD COLUMN farmer_id VARCHAR(36)"),
            ("buyer_id", "ALTER TABLE voice_sessions ADD COLUMN buyer_id VARCHAR(36)"),
            ("fpo_id", "ALTER TABLE voice_sessions ADD COLUMN fpo_id VARCHAR(36)"),
            ("active_auction_id", "ALTER TABLE voice_sessions ADD COLUMN active_auction_id VARCHAR(36)"),
            ("workflow_stage", "ALTER TABLE voice_sessions ADD COLUMN workflow_stage VARCHAR(40) DEFAULT 'COLLECTING_CROP_DETAILS'"),
            ("conversation_summary", "ALTER TABLE voice_sessions ADD COLUMN conversation_summary TEXT DEFAULT ''"),
            ("unread_events", "ALTER TABLE voice_sessions ADD COLUMN unread_events JSON DEFAULT '[]'"),
            ("last_activity_at", "ALTER TABLE voice_sessions ADD COLUMN last_activity_at DATETIME"),
        ],
        "auctions": [
            ("seller_type", "ALTER TABLE auctions ADD COLUMN seller_type VARCHAR(20) DEFAULT 'FARMER'"),
            ("fpo_id", "ALTER TABLE auctions ADD COLUMN fpo_id VARCHAR(36)"),
        ],
        "proposals": [
            ("seller_type", "ALTER TABLE proposals ADD COLUMN seller_type VARCHAR(20) DEFAULT 'FARMER'"),
            ("fpo_id", "ALTER TABLE proposals ADD COLUMN fpo_id VARCHAR(36)"),
            ("contributing_farmers_count", "ALTER TABLE proposals ADD COLUMN contributing_farmers_count INTEGER DEFAULT 1"),
        ],
        "call_requests": [
            ("seller_type", "ALTER TABLE call_requests ADD COLUMN seller_type VARCHAR(20) DEFAULT 'FARMER'"),
            ("fpo_id", "ALTER TABLE call_requests ADD COLUMN fpo_id VARCHAR(36)"),
        ],
        "conference_rooms": [
            ("seller_type", "ALTER TABLE conference_rooms ADD COLUMN seller_type VARCHAR(20) DEFAULT 'FARMER'"),
            ("fpo_id", "ALTER TABLE conference_rooms ADD COLUMN fpo_id VARCHAR(36)"),
        ],
        "buyers": [
            ("profile_completed", "ALTER TABLE buyers ADD COLUMN profile_completed BOOLEAN DEFAULT 0"),
            ("procurement_area", "ALTER TABLE buyers ADD COLUMN procurement_area VARCHAR(200) DEFAULT ''"),
            ("quality_requirement", "ALTER TABLE buyers ADD COLUMN quality_requirement VARCHAR(200) DEFAULT 'Standard physical quality check'"),
            ("transport_preference", "ALTER TABLE buyers ADD COLUMN transport_preference VARCHAR(80) DEFAULT 'buyer_pickup'"),
            ("payment_preference", "ALTER TABLE buyers ADD COLUMN payment_preference VARCHAR(80) DEFAULT 'Bank Transfer / NEFT'"),
        ],
        "buyer_preferences": [
            ("crop_slug", "ALTER TABLE buyer_preferences ADD COLUMN crop_slug VARCHAR(60) DEFAULT ''"),
            ("crop_subtype", "ALTER TABLE buyer_preferences ADD COLUMN crop_subtype VARCHAR(40) DEFAULT 'any'"),
            ("required_qty_kg", "ALTER TABLE buyer_preferences ADD COLUMN required_qty_kg NUMERIC(12,2)"),
            ("remaining_capacity_kg", "ALTER TABLE buyer_preferences ADD COLUMN remaining_capacity_kg NUMERIC(12,2)"),
            ("min_price_per_kg", "ALTER TABLE buyer_preferences ADD COLUMN min_price_per_kg NUMERIC(12,2)"),
            ("max_price_per_kg", "ALTER TABLE buyer_preferences ADD COLUMN max_price_per_kg NUMERIC(12,2)"),
            ("quality_requirement", "ALTER TABLE buyer_preferences ADD COLUMN quality_requirement VARCHAR(200) DEFAULT ''"),
            ("transport_preference", "ALTER TABLE buyer_preferences ADD COLUMN transport_preference VARCHAR(80) DEFAULT ''"),
        ],
        "crop_lots": [
            ("crop_subtype", "ALTER TABLE crop_lots ADD COLUMN crop_subtype VARCHAR(40) DEFAULT 'any'"),
            ("allow_partial", "ALTER TABLE crop_lots ADD COLUMN allow_partial BOOLEAN DEFAULT 0"),
            ("transport_preference", "ALTER TABLE crop_lots ADD COLUMN transport_preference VARCHAR(80) DEFAULT 'buyer_pickup'"),
        ],
    }

    with engine.begin() as conn:
        for table_name, alters in migrations.items():
            if table_name not in tables:
                continue
            existing = {col["name"] for col in insp.get_columns(table_name)}
            for col, sql in alters:
                if col not in existing:
                    conn.execute(text(sql))
        # Mark existing buyers with preferences as profile_completed=1
        if "buyers" in tables and "buyer_preferences" in tables:
            conn.execute(text(
                "UPDATE buyers SET profile_completed = 1 WHERE profile_completed = 0 "
                "AND EXISTS (SELECT 1 FROM buyer_preferences bp WHERE bp.buyer_id = buyers.id)"
            ))


def init_db() -> None:
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _migrate_voice_session_columns()
