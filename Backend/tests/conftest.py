"""Test set up: a temporary SQLite database and a controllable "today' so the tests don't need PostgreSQL."""
import os
import sys
import tempfile
from datetime import date, timedelta

import pytest
from sqlalchemy import event

# By default a temporary SQLite file is used. To run the same tests against PostgreSQL, set
# TEST_DATABASE_URL, e.g. postgresql+pg8000://postgres:Postgres123@localhost:5432/hit_test
_db_file = os.path.join(tempfile.mkdtemp(), "hit_test.db")
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", f"sqlite:///{_db_file}")
os.environ["SECRET_KEY"] = "NIYN05yNMllQJxy5tVVqQJP3GYYqwyz7GhNbrMdCsptjsKeeoKEeo9A2rL2k_8Sk"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402  (imported after the environment is set)
from fastapi.testclient import TestClient  # noqa: E402


if main.engine.dialect.name == "sqlite":
    @event.listens_for(main.engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        # SQLite only enforces ON DELETE CASCADE when foreign keys are switched on.
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


class Clock:
    """Lets a test move "today" forward to check streaks across days and weeks."""
    def __init__(self):
        real = date.today()
        self.today = real - timedelta(days=real.weekday())   # Monday of the current week

    def __call__(self):
        return self.today


@pytest.fixture()
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(main, "get_today", c)
    return c


@pytest.fixture()
def client(clock):
    main.engine.dispose()
    main.Base.metadata.drop_all(bind=main.engine)
    main.Base.metadata.create_all(bind=main.engine)
    with TestClient(main.app) as c:
        yield c


def register_and_login(client, username, password="Secret@123"):
    r = client.post("/auth/register", json={"username": username, "email": f"{username}@example.com", "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def shanki(client):
    return register_and_login(client, "shanki")


@pytest.fixture()
def rajan(client):
    return register_and_login(client, "rajan")
