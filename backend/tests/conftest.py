import os

# Tests run against a dedicated database so they never touch development data.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://greenhire:greenhire@localhost:5432/greenhire_test")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-long-enough-for-hs256-ok")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import engine


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c
