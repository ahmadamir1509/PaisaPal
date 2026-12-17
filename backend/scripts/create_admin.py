"""Create the administrator account, or set a new password for it.

Run in the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.create_admin --email you@gmail.com --name "Your Name"

The password is asked for twice and is not shown while you type. If the email already belongs to an account,
that account becomes an admin and gets the new password; its records are kept.
"""

import argparse
import getpass
import sys

from pydantic import ValidationError

from database.db import connect, init_db, transaction
from schemas.auth import RegisterRequest
from services import auth_service


def make_admin(conn, email: str, name: str, password: str) -> bool:
    """Returns True if a new account was created, False if an existing one was promoted or updated."""
    data = RegisterRequest(email=email, full_name=name, password=password)  # same rules as normal sign-up
    row = conn.execute("SELECT id FROM users WHERE email = ?", (data.email,)).fetchone()
    user_id = row["id"] if row else auth_service.register_user(conn, data.email, data.full_name, data.password)["id"]
    with transaction(conn):
        conn.execute("UPDATE users SET role = 'admin', is_active = 1 WHERE id = ?", (user_id,))
        if row:
            auth_service.set_password(conn, user_id, data.password)
    return row is None


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update the PaisaPal administrator.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    password = getpass.getpass("New admin password: ")
    if password != getpass.getpass("Repeat the password: "):
        sys.exit("The passwords do not match. Nothing was changed.")
    init_db()
    conn = connect()
    try:
        created = make_admin(conn, args.email, args.name, password)
    except ValidationError as exc:
        sys.exit(exc.errors()[0]["msg"].removeprefix("Value error, ") + " Nothing was changed.")
    finally:
        conn.close()
    print("Admin account created." if created else "This account is now an admin with the new password.")


if __name__ == "__main__":
    main()
