import os
import sys
from pathlib import Path
from logging.config import fileConfig

# Make src/ importable when running alembic directly (outside pytest)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import engine_from_config, pool

from alembic import context

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import all models so autogenerate can detect them
from quidfi.db.base import Base  # noqa: E402
import quidfi.db.models  # noqa: E402, F401

target_metadata = Base.metadata

# Allow DATABASE_URL_SYNC env var to override alembic.ini
database_url = os.environ.get("DATABASE_URL_SYNC") or config.get_main_option("sqlalchemy.url")


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = database_url
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
