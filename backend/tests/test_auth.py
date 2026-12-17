"""Authentication API tests (register, login, logout, me, token handling)."""

from tests.conftest import register_and_login


def test_register_returns_user_without_password(client):
    r = client.post("/api/auth/register", json={"email": "Sara@Example.com", "full_name": "Sara", "password": "pass1234!"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "sara@example.com"  # normalised
    assert body["currency"] == "PKR"
    assert "password" not in r.text and "password_hash" not in r.text


def test_password_is_stored_as_argon2_hash(client, conn):
    client.post("/api/auth/register", json={"email": "a@example.com", "full_name": "A", "password": "pass1234!"})
    stored = conn.execute("SELECT password_hash FROM users").fetchone()["password_hash"]
    assert stored.startswith("$argon2id$")
    assert "pass1234!" not in stored


def test_duplicate_email_rejected_case_insensitive(client):
    payload = {"email": "dup@example.com", "full_name": "A", "password": "pass1234!"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    payload["email"] = "DUP@example.com"
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 409


def test_weak_password_and_bad_email_rejected(client):
    assert client.post("/api/auth/register", json={"email": "x@example.com", "full_name": "X", "password": "short1"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "x@example.com", "full_name": "X", "password": "lettersonly"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "not-an-email", "full_name": "X", "password": "pass1234!"}).status_code == 422


def test_login_and_me(client):
    session = register_and_login(client)
    r = client.get("/api/auth/me", headers=session["headers"])
    assert r.status_code == 200
    assert r.json()["email"] == "ali@example.com"


def test_wrong_password_and_unknown_email_get_same_error(client):
    register_and_login(client)
    wrong = client.post("/api/auth/login", json={"email": "ali@example.com", "password": "wrong999"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong999"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_token_stored_only_as_hash(client, conn):
    session = register_and_login(client)
    stored = conn.execute("SELECT token_hash FROM sessions").fetchone()["token_hash"]
    assert stored != session["token"] and len(stored) == 64


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer made-up-token"}).status_code == 401


def test_logout_revokes_token_immediately(client):
    session = register_and_login(client)
    assert client.post("/api/auth/logout", headers=session["headers"]).status_code == 204
    assert client.get("/api/auth/me", headers=session["headers"]).status_code == 401


def test_expired_token_rejected(client, conn):
    session = register_and_login(client)
    conn.execute("UPDATE sessions SET created_at = '2020-01-01T00:00:00.000Z', expires_at = '2020-01-02T00:00:00.000Z'")
    conn.commit()
    assert client.get("/api/auth/me", headers=session["headers"]).status_code == 401


def test_each_token_identifies_its_own_user(client):
    ali = register_and_login(client, "ali@example.com")
    sara = register_and_login(client, "sara@example.com", full_name="Sara")
    assert client.get("/api/auth/me", headers=ali["headers"]).json()["email"] == "ali@example.com"
    assert client.get("/api/auth/me", headers=sara["headers"]).json()["email"] == "sara@example.com"
