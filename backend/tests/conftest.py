"""Test fixtures: every test gets its own empty, temporary SQLite database."""

import pytest
from fastapi.testclient import TestClient

from config.settings import get_settings
from database.db import connect, init_db


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch):
    """Argon2 is deliberately slow; tests use a cheap setting (production keeps the default)."""
    from argon2 import PasswordHasher

    from services import auth_service

    monkeypatch.setattr(auth_service, "_hasher", PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1))


@pytest.fixture(autouse=True)
def temp_database(tmp_path, monkeypatch):
    db_file = tmp_path / "test_paisapal.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    # Tests never use the real Gemini key from .env: no network calls, no quota used.
    # Gemini behaviour is tested with a fake client (tests/test_gemini.py).
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("EMAIL_DNS_CHECK", "false")
    monkeypatch.setenv("SMTP_USER", "")  # tests never send real email
    monkeypatch.setenv("SMTP_PASSWORD", "")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    get_settings.cache_clear()
    init_db()
    from api import agent as agent_api
    from memory import short_term
    from services import categorizer, gemini_service, throttle

    gemini_service.set_gemini_service(None)
    categorizer.reset()
    agent_api.reset_throttle()
    throttle.reset()
    short_term.clear_all()
    yield db_file
    gemini_service.set_gemini_service(None)
    get_settings.cache_clear()


@pytest.fixture
def conn(temp_database):
    c = connect(temp_database)
    yield c
    c.close()


@pytest.fixture
def client(temp_database):
    from main import app

    with TestClient(app) as c:  # "with" runs the start-up code (init_db)
        yield c


def register_and_login(client, email="ali@example.com", password="secret123!", full_name="Ali Khan") -> dict:
    r = client.post("/api/auth/register", json={"email": email, "full_name": full_name, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    data = r.json()
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture
def make_user(conn):
    """Insert a user directly (for database-level tests). Returns the new id."""

    def _make(email="user@example.com"):
        cur = conn.execute(
            "INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)",
            (email, "Test User", "x" * 40),
        )
        conn.commit()
        return cur.lastrowid

    return _make
