"""Authentication logic: password hashing and session tokens.

Design (agreed in Phase 1):
  * Passwords are hashed with Argon2id (argon2-cffi). The plain password is never stored.
  * On login a random 256-bit token is generated and given to the browser ONCE.
    The database stores only its SHA-256 hash, so a leaked database file does not
    reveal usable tokens.
  * Logout sets revoked_at, so the token stops working immediately (unlike a JWT,
    which stays valid until it expires).
  * The user's identity always comes from the token, never from a user_id sent by
    the frontend.
"""

import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from config.settings import get_settings
from database.db import transaction
from database.models import to_iso, utc_now_iso

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
# Used when the email does not exist, so a failed login takes the same time
# whether or not the account exists (prevents discovering registered emails).
_DUMMY_HASH = _hasher.hash("paisapal-dummy-password-1")


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class AccountDisabled(Exception):
    pass


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _public_user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "currency": row["currency"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


def register_user(conn: sqlite3.Connection, email: str, full_name: str, password: str) -> dict:
    password_hash = hash_password(password)
    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)",
                (email, full_name, password_hash),
            )
    except sqlite3.IntegrityError as exc:
        if "users.email" in str(exc):
            raise EmailAlreadyRegistered from exc
        raise
    row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _public_user(row)


def authenticate(conn: sqlite3.Connection, email: str, password: str) -> dict:
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        verify_password(_DUMMY_HASH, password)  # equalise timing
        raise InvalidCredentials
    if not verify_password(row["password_hash"], password):
        raise InvalidCredentials
    if not row["is_active"]:  # only said to someone who knows the password
        raise AccountDisabled
    if _hasher.check_needs_rehash(row["password_hash"]):
        with transaction(conn):
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
    return _public_user(row)


def create_session(conn: sqlite3.Connection, user_id: int) -> tuple[str, datetime]:
    """Return (plain_token, expires_at). Only the token's hash is stored."""
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=get_settings().session_ttl_hours)
    with transaction(conn):
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
            (user_id, hash_token(token), to_iso(expires_at)),
        )
    return token, expires_at


def get_user_for_token(conn: sqlite3.Connection, token: str) -> dict | None:
    """Return the user for a valid, unexpired, unrevoked token, else None."""
    now = utc_now_iso()
    row = conn.execute(
        """
        SELECT u.*, s.id AS session_id
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ? AND u.is_active = 1
        """,
        (hash_token(token), now),
    ).fetchone()
    if row is None:
        return None
    with transaction(conn):
        conn.execute("UPDATE sessions SET last_used_at = ? WHERE id = ?", (now, row["session_id"]))
    user = _public_user(row)
    user["session_id"] = row["session_id"]
    return user


def revoke_all_sessions(conn: sqlite3.Connection, user_id: int) -> None:
    """Log the account out everywhere. The caller owns the transaction."""
    conn.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (utc_now_iso(), user_id))


def set_password(conn: sqlite3.Connection, user_id: int, password: str) -> None:
    """Store a new password and log out every device. The caller owns the transaction."""
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user_id))
    revoke_all_sessions(conn, user_id)


def revoke_session(conn: sqlite3.Connection, session_id: int) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (utc_now_iso(), session_id),
        )
