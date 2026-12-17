"""SQLite connection handling and automatic database initialisation.

How it connects to the rest of the app:
  * main.py calls init_db() once at start-up, so tables are created automatically.
  * API routes receive a connection through the FastAPI dependency get_db().
  * Multi-step writes use `with transaction(conn):`, so they either all succeed or
    are all rolled back.

All queries in the project use parameter placeholders (?), never string formatting,
which prevents SQL injection.
"""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from config.settings import BACKEND_DIR, get_settings

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
SCHEMA_VERSION = 2

EXPECTED_TABLES = (
    "users",
    "sessions",
    "expenses",
    "budgets",
    "financial_goals",
    "recurring_expenses",
    "user_memory",
    "pending_actions",
    "password_resets",
    "admin_log",
)


def get_database_path() -> Path:
    path = Path(get_settings().database_path)
    if not path.is_absolute():
        path = BACKEND_DIR / path  # relative paths are relative to backend/
    return path


def connect(path: Path | None = None) -> sqlite3.Connection:
    """Open a connection with the settings every PaisaPal connection needs."""
    db_path = path or get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["amount_paisa"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite disables FK checks unless asked
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _upgrade_from_v1(conn: sqlite3.Connection) -> None:
    """Bring a version 1 database file up to date WITHOUT losing rows. Safe to run on any version."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    if columns and "role" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin'))")
    if columns and "is_active" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))")
    # SQLite cannot change a CHECK, so pending_actions is rebuilt: renamed here, copied back in _copy_old_approvals.
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'pending_actions'").fetchone()
    if row and "delete_user" not in row["sql"]:
        conn.execute("ALTER TABLE pending_actions RENAME TO pending_actions_v1")
        conn.execute("DROP INDEX IF EXISTS idx_pending_user_status")
    conn.commit()


def _copy_old_approvals(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'pending_actions_v1'").fetchone():
        columns = "id, user_id, action_type, target_id, summary, payload, status, created_at, expires_at, resolved_at"
        conn.execute(f"INSERT OR IGNORE INTO pending_actions ({columns}) SELECT {columns} FROM pending_actions_v1")  # noqa: S608
        conn.execute("DROP TABLE pending_actions_v1")


def init_db(path: Path | None = None) -> None:
    """Create all tables, indexes and triggers if they do not exist yet."""
    conn = connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")  # better concurrent reads
        _upgrade_from_v1(conn)
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        _copy_old_approvals(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        logger.info("Database ready (schema v%s)", SCHEMA_VERSION)
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Commit if the block succeeds, roll back everything if it raises."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request, always closed afterwards."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def database_status() -> dict:
    """Small read-only check used by /api/health (never returns user data)."""
    conn = connect()
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        present = {r["name"] for r in rows}
        missing = [t for t in EXPECTED_TABLES if t not in present]
        return {
            "connected": True,
            "schema_version": version,
            "tables": len([t for t in EXPECTED_TABLES if t in present]),
            "missing_tables": missing,
        }
    finally:
        conn.close()
