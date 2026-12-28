from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _build_engine(database_url: str):
    kwargs: dict = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **kwargs)
    schema = get_settings().database_schema
    if schema:
        if schema != "liquidityos":
            raise RuntimeError("Unsupported database schema.")
        @event.listens_for(engine, "connect")
        def use_private_schema(connection, _record):
            previous = connection.autocommit
            try:
                connection.autocommit = True
                with connection.cursor() as cursor:
                    cursor.execute("SET search_path TO liquidityos")
                    cursor.execute("SELECT current_schema(), current_user")
                    if cursor.fetchone() != ("liquidityos", "liquidityos_app"):
                        raise RuntimeError("Private database schema is unavailable.")
            finally:
                connection.autocommit = previous
    return engine


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> tuple[bool, str]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except Exception as exc:
        return False, f"unavailable: {exc.__class__.__name__}"
