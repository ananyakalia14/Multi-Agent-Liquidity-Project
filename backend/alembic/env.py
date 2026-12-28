from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.core.config import get_settings
from app.db.base import Base
from app.db import models  # noqa: F401  -- ensure models are registered on Base.metadata
from app.agents.tracing import trace_models  # noqa: F401  -- register agent trace models
from app.agents import orchestration_models  # noqa: F401  -- register orchestration models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        if settings.database_schema:
            if settings.database_schema != "liquidityos":
                raise RuntimeError("Unsupported private database schema.")
            connection.execute(text("SET search_path TO liquidityos"))
            if connection.execute(text("SELECT current_schema()")).scalar() != "liquidityos" or connection.execute(text("SELECT current_user")).scalar() != "liquidityos_app":
                raise RuntimeError("Private database schema not available.")
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
