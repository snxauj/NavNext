"""Alembic environment.

Before applying upgrades, a timestamped backup of the SQLite database is
created in data/backups/ (per requirement: 数据库升级前自动备份).
"""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, engine_from_config, pool

from app.config import PROJECT_ROOT, settings
import app.models  # noqa: F401  - registers all tables on Base.metadata
from app.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

DB_PATH = settings.database_path
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"


def backup_database() -> None:
    """Copy the SQLite file into data/backups/ before a schema upgrade."""
    if not DB_PATH.exists():
        return  # nothing to back up on a fresh install
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = BACKUP_DIR / f"navnext_pre_migration_{ts}.db"
    shutil.copy2(DB_PATH, dest)
    # Also copy WAL/SHM if present so the backup is consistent.
    for suffix in ("-wal", "-shm"):
        side = Path(str(DB_PATH) + suffix)
        if side.exists():
            shutil.copy2(side, BACKUP_DIR / f"{dest.name}{suffix}")
    print(f"[alembic] backup created: {dest}")


def run_migrations_offline() -> None:
    context.configure(
        url=f"sqlite:///{DB_PATH}",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = f"sqlite:///{DB_PATH}"
    connectable = engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        backup_database()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # needed for SQLite ALTER operations
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
