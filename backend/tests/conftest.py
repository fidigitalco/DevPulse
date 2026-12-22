import os
import tempfile
import uuid
from collections.abc import Callable, Iterator

import pytest

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)  # noqa: SIM115
# TEST_DATABASE_URL runs the whole suite against that database (e.g. PostgreSQL); its schema is
# wiped first. Without it, a throwaway SQLite file is used.
_test_db = os.environ.get("TEST_DATABASE_URL")
if _test_db:
    from sqlalchemy import create_engine, text

    with create_engine(_test_db).begin() as _conn:
        _conn.execute(text("DROP SCHEMA public CASCADE"))
        _conn.execute(text("CREATE SCHEMA public"))
os.environ["DATABASE_URL"] = _test_db or f"sqlite:///{_tmp.name}"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["COOKIE_SECURE"] = "false"
os.environ["ALLOW_REGISTRATION"] = "true"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["FX_REFRESH_ENABLED"] = "false"
os.environ["SECRET_KEY_FILE"] = _tmp.name + ".key"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("SMTP_HOST", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.auth.ratelimit import login_limiter, mail_limiter  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, Workspace  # noqa: E402

PASSWORD = "correct horse battery staple"
USER_A = {"name": "Alice Example", "email": "alice@example.com", "password": PASSWORD}


def register(client: TestClient, name: str, email: str, password: str = PASSWORD):
    res = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert res.status_code == 201, res.text
    return res


def set_plan(email: str, plan: str) -> None:
    with SessionLocal() as db:
        owner = db.query(User).filter(User.email == email).one()
        for ws in db.query(Workspace).filter(Workspace.owner_id == owner.id):
            ws.plan, ws.plan_until = plan, None
        db.commit()


def login(client: TestClient, email: str, password: str = PASSWORD):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res


@pytest.fixture(scope="session", autouse=True)
def _user_a() -> None:
    """Register user A once; registration seeds a full demo workspace, which is slow."""
    with TestClient(app) as c:
        register(c, USER_A["name"], USER_A["email"])


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    login_limiter.reset()
    mail_limiter.reset()


@pytest.fixture()
def anon() -> Iterator[TestClient]:
    """A client with no session."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Signed in as user A, with A's workspace reset to its initial demo state."""
    with TestClient(app) as c:
        set_plan(USER_A["email"], "pro")  # most tests look at the whole workspace
        login(c, USER_A["email"])
        assert c.post("/api/demo/reset").status_code == 204
        yield c


@pytest.fixture()
def make_user() -> Iterator[Callable[[str], TestClient]]:
    """Factory: register a new user (with their own demo workspace) and return a signed-in client."""
    clients: list[TestClient] = []

    def _make(name: str = "User") -> TestClient:
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        # A random suffix: id(c) is reused once an earlier test's client is garbage-collected.
        email = f"{name.lower().replace(' ', '.')}.{uuid.uuid4().hex[:12]}@example.com"
        register(c, name, email)
        set_plan(email, "pro")
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
