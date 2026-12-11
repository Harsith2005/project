import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TEST_DB = ROOT / "test_sales360.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(TEST_DB) + suffix)
    if p.exists():
        p.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["EMAIL_PROVIDER"] = "console"
os.environ["PAYMENT_PROVIDER"] = "none"
os.environ["ENVIRONMENT"] = "development"
os.environ["UPLOAD_DIR"] = (ROOT / "test_uploads").as_posix()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database.base import Base  # noqa: E402
from app.database.session import engine  # noqa: E402
import app.models  # noqa: E402,F401
from app.main import app  # noqa: E402

PASSWORD = "Test@12345"


@pytest.fixture(scope="session")
def client():
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()


class Session_:
    def __init__(self, client, token):
        self.c = client
        self.h = {"Authorization": f"Bearer {token}"}

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self.h, **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers=self.h, **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)


def register(client, org_name, email):
    r = client.post("/api/auth/register-organization", json={
        "organization_name": org_name, "full_name": "Admin User", "email": email, "password": PASSWORD,
        "timezone": "UTC", "currency": "USD"})
    assert r.status_code == 201, r.text
    return Session_(client, r.json()["access_token"])


def add_member(admin: Session_, email, role, **extra):
    r = admin.post("/api/users", json={"full_name": email.split("@")[0].title(), "email": email,
                                       "password": PASSWORD, "role": role, **extra})
    assert r.status_code == 201, r.text
    r = admin.c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return Session_(admin.c, r.json()["access_token"]), r.json()["user"]["id"]


@pytest.fixture(scope="session")
def acme(client):
    admin = register(client, "Acme Test", "admin@acme.example")
    org = {"admin": admin}
    for key, role in (("manager", "sales_manager"), ("sales", "sales_executive"), ("sales2", "sales_executive"),
                      ("finance", "finance_executive"), ("support", "support_executive"),
                      ("onboarding", "onboarding_executive"), ("management", "management")):
        s, uid = add_member(admin, f"{key}@acme.example", role)
        org[key], org[key + "_id"] = s, uid
    return org
