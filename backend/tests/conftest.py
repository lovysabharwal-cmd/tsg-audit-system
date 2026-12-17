import os
import tempfile

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://tsg:tsg_dev_pw@localhost:5432/tsg_audit_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256-signing")
os.environ["APP_ENV"] = "test"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="tsg-test-storage-")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_demo, seed_roles  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_roles(db)
        seed_demo(db)
        db.commit()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def login(client, ident, pw="Demo@1234"):
    r = client.post("/api/v1/auth/login", json={"identifier": ident, "password": pw, "device": {"model": "test"}})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def tokens(client):
    return {k: login(client, v) for k, v in {
        "super": "superadmin@tsg.demo", "admin": "admin@tsg.demo", "manager": "manager@tsg.demo",
        "reviewer": "reviewer@tsg.demo", "a1": "auditor1@tsg.demo", "a2": "auditor2@tsg.demo",
        "a3": "AUD-0003", "client": "client@freshmart.demo"}.items()}
