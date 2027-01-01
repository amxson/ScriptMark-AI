import os
import sys
import tempfile
from pathlib import Path

# Isolated database and files; must be set before the app is imported.
os.environ["SCRIPTMARK_DATA"] = tempfile.mkdtemp(prefix="scriptmark-test-")
os.environ.pop("SCRIPTMARK_DB", None)
os.environ["SCRIPTMARK_WORKER"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app import postgres
from app.auth import hasher
from app.db import Base, SessionLocal, engine, init_db
from app.main import app
from app.models import User

PASSWORD = "Test-pass-123"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as db:
        for email in ("a@test.local", "b@test.local"):
            db.add(User(email=email, name=email, password_hash=hasher.hash(PASSWORD)))
        db.commit()


def signed_in(email):
    client = TestClient(app, headers={"X-Requested-With": "scriptmark"})
    assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    return client


@pytest.fixture
def alice():
    return signed_in("a@test.local")


@pytest.fixture
def bob():
    return signed_in("b@test.local")


@pytest.fixture(autouse=True, scope="session")
def drop_test_database():
    yield
    engine.dispose()
    with postgres._connect("postgres") as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{engine.url.database}" WITH (FORCE)')
