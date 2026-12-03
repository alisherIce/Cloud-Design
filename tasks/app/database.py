import os
import time

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from .models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./tasks.db")
engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# Additive columns let the classroom project upgrade its older CRUD schema
# without resetting the PostgreSQL volume or discarding existing tasks.
LEGACY_TASK_COLUMNS = {
    "description": "TEXT NOT NULL DEFAULT ''",
    "priority": "INTEGER NOT NULL DEFAULT 4",
    "project_id": "INTEGER NULL",
    "local_due_date": "DATE NULL",
    "due_at_utc": "TIMESTAMP WITH TIME ZONE NULL",
    "is_all_day": "BOOLEAN NOT NULL DEFAULT FALSE",
    "duration_minutes": "INTEGER NULL",
    "created_at_utc": "TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "updated_at_utc": "TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "schedule_updated_at_utc": "TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "google_event_id": "VARCHAR(512) NULL",
    "google_sync_suppressed": "BOOLEAN NOT NULL DEFAULT FALSE",
}


def _column_type_for_dialect(definition: str, dialect_name: str) -> str:
    if dialect_name == "sqlite":
        return definition.replace("TIMESTAMP WITH TIME ZONE", "TIMESTAMP")
    return definition


def _upgrade_legacy_tasks(connection):
    inspector = inspect(connection)
    if not inspector.has_table("tasks"):
        return
    existing = {column["name"] for column in inspector.get_columns("tasks")}
    dialect_name = connection.dialect.name
    for name, definition in LEGACY_TASK_COLUMNS.items():
        if name not in existing:
            safe_type = _column_type_for_dialect(definition, dialect_name)
            connection.execute(text(f'ALTER TABLE tasks ADD COLUMN "{name}" {safe_type}'))
    if dialect_name in {"postgresql", "sqlite"}:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_tasks_owner_id ON tasks (owner_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_tasks_project_id ON tasks (project_id)"))


def init_db() -> None:
    for attempt in range(30):
        try:
            with engine.begin() as connection:
                # All task replicas share PostgreSQL; serialize first-boot DDL.
                if connection.dialect.name == "postgresql":
                    connection.execute(text("SELECT pg_advisory_xact_lock(802552504)"))
                Base.metadata.create_all(connection)
                _upgrade_legacy_tasks(connection)
            return
        except Exception:
            if attempt == 29:
                raise RuntimeError("database migration failed")
            time.sleep(2)
