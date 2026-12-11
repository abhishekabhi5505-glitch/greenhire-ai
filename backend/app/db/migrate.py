"""Run Alembic migrations from inside the app (serverless hosting has no start script to do it).

A Postgres advisory lock makes sure only one cold-starting function migrates at a time; the others wait, then find
the database already at the latest version. Checking an up-to-date database takes one quick query.
"""
import logging
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from alembic import command
from app.core.config import get_settings

log = logging.getLogger(__name__)
BACKEND = Path(__file__).resolve().parents[2]
LOCK_ID = 7_310_552_014  # any fixed number; only GreenHire uses it


def upgrade_head() -> None:
    cfg = Config()  # no ini file, so Alembic leaves the app's logging alone
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    engine = create_engine(get_settings().database_url, poolclass=NullPool, connect_args={"connect_timeout": 10})
    try:
        with engine.connect() as lock:
            lock.execute(text("SELECT pg_advisory_lock(:k)"), {"k": LOCK_ID})
            try:
                command.upgrade(cfg, "head")
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_ID})
    finally:
        engine.dispose()
    log.info("database migrations are up to date")
