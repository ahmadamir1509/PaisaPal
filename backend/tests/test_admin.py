"""Administrator, forgotten password by email, email check, and the upgrade of an older database file."""

import re
import smtplib
import sqlite3

import pytest

from database.db import connect, init_db
from scripts.create_admin import make_admin
from services import password_reset
from tests.conftest import register_and_login

ADMIN = {"email": "boss@example.com", "password": "admin-pass-1!"}


@pytest.fixture
def admin(client, conn):
    make_admin(conn, ADMIN["email"], "Boss", ADMIN["password"])
    data = client.post("/api/auth/login", json=ADMIN).json()
    return {"id": data["user"]["id"], "role": data["user"]["role"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture
def ali(client):
    user = register_and_login(client)
    client.post("/api/expenses", headers=user["headers"], json={
        "amount": 850.5, "category": "Groceries", "transaction_date": "2026-12-10", "description": "Vegetables"})
    return user


def login(client, password="secret123!", email="ali@example.com"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# ---------------------------------------------------------------- access
ROUTES = [("GET", "/overview"), ("GET", "/users"), ("GET", "/users/1"), ("PUT", "/users/1/status"), 
          ("DELETE", "/users/1"), ("GET", "/activity")]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_normal_users_and_visitors_cannot_use_admin_routes(client, ali, method, path):
    body = {"is_active": False} if method == "PUT" else None
    assert client.request(method, f"/api/admin{path}", json=body, headers=ali["headers"]).status_code == 403
    assert client.request(method, f"/api/admin{path}", json=body).status_code == 401


def test_sign_up_cannot_create_an_admin(client):
    r = client.post("/api/auth/register", json={
        "email": "x@example.com", "full_name": "X", "password": "pass1234!", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "user"


# ---------------------------------------------------------------- seeing information
def test_admin_sees_users_and_their_records(client, admin, ali):
    assert admin["role"] == "admin"
    o = client.get("/api/admin/overview", headers=admin["headers"]).json()
    assert (o["users"], o["active"], o["disabled"], o["transactions"], o["total_spent"]) == (1, 1, 0, 1, 850.5)

    found = client.get("/api/admin/users?search=ALI", headers=admin["headers"]).json()
    assert found["total"] == 1 and found["items"][0]["email"] == "ali@example.com"
    assert client.get("/api/admin/users?search=%25", headers=admin["headers"]).json()["total"] == 0  # % is text, not a wildcard

    r = client.get(f"/api/admin/users/{ali['user']['id']}", headers=admin["headers"])
    assert r.json()["expenses"][0]["amount"] == 850.5
    assert "password" not in r.text and "token" not in r.text
    assert client.get("/api/admin/activity", headers=admin["headers"]).json()[0]["action"] == "viewed_records"


# ---------------------------------------------------------------- disable, delete
def test_disabling_logs_the_user_out_and_enabling_restores_access(client, admin, ali):
    url = f"/api/admin/users/{ali['user']['id']}/status"
    assert client.put(url, json={"is_active": False}, headers=admin["headers"]).status_code == 200
    assert client.get("/api/expenses", headers=ali["headers"]).status_code == 401
    assert login(client).status_code == 403
    assert login(client, "wrong-pass-1!").status_code == 401  # "disabled" is only said to someone with the right password
    client.put(url, json={"is_active": True}, headers=admin["headers"])
    assert login(client).status_code == 200


def test_deleting_a_user_needs_confirmation(client, conn, admin, ali):
    uid = ali["user"]["id"]
    r = client.delete(f"/api/admin/users/{uid}", headers=admin["headers"])
    assert r.status_code == 202
    assert conn.execute("SELECT COUNT(*) FROM users WHERE id = ?", (uid,)).fetchone()[0] == 1  # nothing happened yet
    approve = f"/api/approvals/{r.json()['id']}/approve"
    assert client.post(approve, headers=ali["headers"]).status_code == 404  # only the admin who asked can confirm
    assert client.post(approve, headers=admin["headers"]).status_code == 200
    assert conn.execute("SELECT COUNT(*) FROM users WHERE id = ?", (uid,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0
    last = client.get("/api/admin/activity", headers=admin["headers"]).json()[0]
    assert (last["action"], last["target_email"]) == ("deleted_user", "ali@example.com")


def test_delete_is_refused_if_the_requester_is_no_longer_admin(client, conn, admin, ali):
    r = client.delete(f"/api/admin/users/{ali['user']['id']}", headers=admin["headers"])
    conn.execute("UPDATE users SET role = 'user' WHERE id = ?", (admin["id"],))
    conn.commit()
    assert client.post(f"/api/approvals/{r.json()['id']}/approve", headers=admin["headers"]).status_code >= 400
    assert conn.execute("SELECT COUNT(*) FROM users WHERE email = 'ali@example.com'").fetchone()[0] == 1


def test_admin_accounts_are_protected(client, admin):
    base = f"/api/admin/users/{admin['id']}"
    assert client.put(f"{base}/status", json={"is_active": False}, headers=admin["headers"]).status_code == 409
    assert client.delete(base, headers=admin["headers"]).status_code == 409


# ---------------------------------------------------------------- forgotten password
def forgot(client, email="ali@example.com"):
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset(client, code, password="brand-new-9!"):
    return client.post("/api/auth/reset-password", json={"email": "ali@example.com", "code": code, "password": password})


class FakeSMTP:
    """Stands in for the mail server and records what would be sent."""

    sent: list = []
    login_error = None

    def __init__(self, host, port, timeout):
        self.address, self.encrypted = (host, port), False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context):
        assert context.check_hostname
        self.encrypted = True

    def login(self, user, password):
        assert self.encrypted, "the password must never travel unencrypted"
        if FakeSMTP.login_error:
            raise FakeSMTP.login_error
        self.credentials = (user, password)

    def send_message(self, message):
        FakeSMTP.sent.append({"to": message["To"], "text": message.get_content(), "login": self.credentials, "server": self.address})


@pytest.fixture
def mailbox(monkeypatch):
    from config.settings import get_settings
    monkeypatch.setenv("SMTP_USER", "paisapal@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    get_settings.cache_clear()
    FakeSMTP.sent, FakeSMTP.login_error = [], None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


def code_in(mail):
    return re.search(r"\b[A-Z2-9]{4}-[A-Z2-9]{4}\b", mail["text"]).group()


def test_forgotten_password_code_is_emailed_and_works_once(client, conn, admin, ali, mailbox, caplog):
    answers = [forgot(client, e) for e in ("ali@example.com", "nobody@example.com", ADMIN["email"])]
    assert {a.status_code for a in answers} == {202} and len({a.text for a in answers}) == 1
    assert [m["to"] for m in mailbox.sent] == ["ali@example.com"]  # nobody else gets mail, not even the admin
    assert mailbox.sent[0]["login"] == ("paisapal@example.com", "abcdefghijklmnop")
    assert mailbox.sent[0]["server"] == ("smtp.gmail.com", 587)

    code = code_in(mailbox.sent[0])
    assert code not in caplog.text and code not in answers[0].text
    stored = conn.execute("SELECT code_hash FROM password_resets WHERE status = 'issued'").fetchone()["code_hash"]
    assert stored.startswith("$argon2id$")

    assert reset(client, code, "nospecial99").status_code == 422
    assert reset(client, code.lower().replace("-", " ")).status_code == 204  # typed a little differently
    assert client.get("/api/auth/me", headers=ali["headers"]).status_code == 401  # logged out everywhere
    assert login(client).status_code == 401
    assert login(client, "brand-new-9!").status_code == 200
    assert reset(client, code, "another-one-9!").status_code == 400  # a code works once


def test_a_new_code_replaces_the_old_one_and_requests_are_limited(client, ali, mailbox):
    assert [forgot(client).status_code for _ in range(4)] == [202, 202, 202, 429]
    codes = [code_in(m) for m in mailbox.sent]
    assert reset(client, codes[0]).status_code == 400
    assert reset(client, codes[-1]).status_code == 204


def test_code_stops_after_five_wrong_tries(client, ali, mailbox):
    forgot(client)
    for _ in range(5):
        assert reset(client, "AAAA-AAAA").status_code == 400
    assert reset(client, code_in(mailbox.sent[0])).status_code == 400


def test_email_problems_are_reported_honestly(client, conn, ali, mailbox, monkeypatch):
    mailbox.login_error = smtplib.SMTPAuthenticationError(535, b"bad credentials")
    r = forgot(client)
    assert r.status_code == 502 and "could not be sent" in r.json()["detail"]
    assert conn.execute("SELECT COUNT(*) FROM password_resets WHERE status = 'issued'").fetchone()[0] == 0

    from config.settings import get_settings
    monkeypatch.setenv("SMTP_PASSWORD", "")
    get_settings.cache_clear()
    assert forgot(client).status_code == 503


def test_expired_code_is_refused(client, conn, ali):
    code, _ = password_reset.issue_code(conn, ali["user"]["id"])
    conn.execute("UPDATE password_resets SET expires_at = '2020-01-01T00:00:00.000Z'")
    conn.commit()
    assert reset(client, code).status_code == 400


# ---------------------------------------------------------------- email and password rules
def check_email(client, email):
    return client.post("/api/auth/check-email", json={"email": email})


def test_email_check(client, ali, monkeypatch):
    assert check_email(client, "ALI@example.com").json()["exists"] is True
    new = check_email(client, "new@example.com").json()
    assert (new["valid"], new["exists"]) == (True, False)
    assert check_email(client, "not an email").json()["valid"] is False

    # A domain that cannot receive mail is refused by the check AND by sign-up itself.
    monkeypatch.setattr("api.auth.email_problem", lambda e: "gmial.example cannot receive email.")
    assert check_email(client, "a@gmial.example").json()["valid"] is False
    r = client.post("/api/auth/register", json={"email": "a@gmial.com", "full_name": "A", "password": "pass1234!"})
    assert r.status_code == 422


def test_email_check_and_login_are_rate_limited(client, ali):
    assert [check_email(client, "a@example.com").status_code for _ in range(31)][-1] == 429
    assert [login(client, "wrong-pass-1!").status_code for _ in range(11)] == [401] * 10 + [429]


def test_password_needs_a_special_character_but_old_passwords_still_log_in(client, conn):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "full_name": "A", "password": "pass 12345"})
    assert r.status_code == 422 and "special character" in r.json()["detail"]
    from services.auth_service import register_user
    register_user(conn, "old@example.com", "Old", "secret123")
    assert login(client, "secret123", "old@example.com").status_code == 200


# ---------------------------------------------------------------- tools
def test_create_admin_promotes_an_existing_account_and_keeps_its_records(client, conn, ali):
    assert make_admin(conn, "ali@example.com", "Ignored", "new-admin-1!") is False
    assert login(client, "new-admin-1!").json()["user"]["role"] == "admin"
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 1


def test_version_1_database_is_upgraded_without_losing_rows(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE COLLATE NOCASE, full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL, currency TEXT NOT NULL DEFAULT 'PKR', created_at TEXT DEFAULT '', updated_at TEXT DEFAULT '');
        CREATE TABLE pending_actions (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            action_type TEXT NOT NULL CHECK (action_type IN ('delete_expense')), target_id INTEGER NOT NULL, summary TEXT NOT NULL,
            payload TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
            resolved_at TEXT);
        CREATE INDEX idx_pending_user_status ON pending_actions(user_id, status);
    """)
    old.execute("INSERT INTO users (email, full_name, password_hash) VALUES ('a@example.com', 'A', ?)", ("x" * 40,))
    old.execute("INSERT INTO pending_actions VALUES (?, 1, 'delete_expense', 1, 's', '{}', 'executed', '2026-01-01', '2026-01-02', NULL)", ("a" * 32,))
    old.commit()
    old.close()

    init_db(path)
    init_db(path)  # and a second start changes nothing
    c = connect(path)
    user = c.execute("SELECT * FROM users").fetchone()
    assert (user["email"], user["role"], user["is_active"]) == ("a@example.com", "user", 1)
    assert c.execute("SELECT COUNT(*) FROM pending_actions").fetchone()[0] == 1
    c.execute("INSERT INTO pending_actions (id, user_id, action_type, target_id, summary, expires_at) "
              "VALUES (?, 1, 'delete_user', 2, 's', '2099-01-01')", ("b" * 32,))
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'pending_actions_v1'").fetchone()
    c.close()
