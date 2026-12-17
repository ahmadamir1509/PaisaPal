"""Forgotten passwords.

  1. The user asks for a reset on the login page. A one-time code is emailed to the address of the account.
     The database keeps only the code's Argon2id hash.
  2. The user enters email + code + a new password. The code works once, for 30 minutes, with 5 tries.
     Success logs the account out everywhere.

Admin accounts are left out on purpose: they are managed with scripts/create_admin.py.
"""

import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from database.db import transaction
from database.models import to_iso, utc_now_iso
from services import auth_service
from services.mailer import MailFailed, send_email

CODE_TTL_MINUTES = 30
MAX_ATTEMPTS = 5
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: easy to read out loud


class InvalidCode(Exception):
    pass


def _normalise(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


def send_code(conn: sqlite3.Connection, email: str) -> None:
    """Email a code. Does nothing for unknown, disabled or admin accounts (the caller never says which).
    Raises MailFailed if the email could not be sent; the unused code is then cancelled."""
    user = conn.execute(
        "SELECT id, email, full_name FROM users WHERE email = ? AND role = 'user' AND is_active = 1", (email,)
    ).fetchone()
    if user is None:
        return
    code, _ = issue_code(conn, user["id"])
    text = (
        f"Hello {user['full_name']},\n\n"
        f"Your PaisaPal password reset code is: {code}\n\n"
        f"It works once, for {CODE_TTL_MINUTES} minutes. Enter it on the Forgot password page.\n"
        "If you did not ask for this, ignore this email. Your password has not changed.\n"
        "Never share this code with anyone.\n"
    )
    try:
        send_email(user["email"], "Your PaisaPal password reset code", text)
    except MailFailed:
        with transaction(conn):
            _close(conn, user["id"])
        raise


def issue_code(conn: sqlite3.Connection, user_id: int) -> tuple[str, str]:
    """Return (code, expires_at). Replaces any earlier open request or code of this user."""
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    expires = to_iso(datetime.now(timezone.utc) + timedelta(minutes=CODE_TTL_MINUTES))
    with transaction(conn):
        _close(conn, user_id)
        conn.execute(
            "INSERT INTO password_resets (user_id, status, code_hash, expires_at) VALUES (?, 'issued', ?, ?)",
            (user_id, auth_service.hash_password(raw), expires),
        )
    return f"{raw[:4]}-{raw[4:]}", expires


def _close(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute(
        "UPDATE password_resets SET status = 'cancelled', resolved_at = ? WHERE user_id = ? AND status IN ('requested', 'issued')",
        (utc_now_iso(), user_id),
    )


def reset_password(conn: sqlite3.Connection, email: str, code: str, new_password: str) -> None:
    """Raises InvalidCode for every failure, so the answer never says which part was wrong."""
    row = conn.execute(
        """SELECT r.* FROM password_resets r JOIN users u ON u.id = r.user_id
           WHERE u.email = ? AND u.is_active = 1 AND r.status = 'issued' AND r.expires_at > ?""",
        (email, utc_now_iso()),
    ).fetchone()
    if row is None:
        raise InvalidCode
    # Count the try BEFORE checking it, so parallel guesses cannot get extra tries.
    with transaction(conn):
        counted = conn.execute(
            "UPDATE password_resets SET attempts = attempts + 1 WHERE id = ? AND status = 'issued' AND attempts < ?",
            (row["id"], MAX_ATTEMPTS),
        ).rowcount
    if not counted or not auth_service.verify_password(row["code_hash"], _normalise(code)):
        raise InvalidCode
    with transaction(conn):
        used = conn.execute(
            "UPDATE password_resets SET status = 'used', resolved_at = ? WHERE id = ? AND status = 'issued'",
            (utc_now_iso(), row["id"]),
        ).rowcount
        if not used:
            raise InvalidCode
        auth_service.set_password(conn, row["user_id"], new_password)
