# PaisaPal – Database Design (Phase 2)

Engine: SQLite 3.50 (built into Python, no server needed). The file is `backend/paisapal.db`.
`database/db.py → init_db()` creates it automatically at start-up from
[backend/database/schema.sql](../backend/database/schema.sql). Schema version: `PRAGMA user_version = 2`.
A version 1 file is upgraded automatically at start-up and keeps its rows.

## Entity–relationship diagram

```mermaid
erDiagram
    users ||--o{ sessions : "logs in with"
    users ||--o{ expenses : owns
    users ||--o{ budgets : sets
    users ||--o{ financial_goals : pursues
    users ||--o{ recurring_expenses : schedules
    users ||--o{ user_memory : "is remembered by"
    users ||--o{ pending_actions : approves
    users ||--o{ password_resets : "forgot password"
    users ||--o{ admin_log : "admin did"
    recurring_expenses |o--o{ expenses : "confirmed as"

    users {
        int id PK
        text email UK "case-insensitive"
        text full_name
        text password_hash "Argon2id"
        text currency "PKR"
        text role "user or admin"
        int is_active "0 = disabled"
    }
    sessions {
        int id PK
        int user_id FK
        text token_hash UK "SHA-256 of token"
        text expires_at
        text revoked_at "set on logout"
    }
    expenses {
        int id PK
        int user_id FK
        int amount_paisa "> 0"
        text category "12 allowed"
        text description
        text transaction_date "valid YYYY-MM-DD"
        text transaction_type "expense | income"
        text source "manual | agent | recurring"
        int recurring_id FK "nullable"
        text idempotency_key "unique per user"
    }
    budgets {
        int id PK
        int user_id FK
        text month "YYYY-MM"
        text category "Overall or category"
        int amount_paisa ">= 0"
        text alert_thresholds "JSON [75,90,100]"
        int is_active
    }
    financial_goals {
        int id PK
        int user_id FK
        text name
        text goal_type
        int target_amount_paisa
        real target_percent
        text category
        int current_amount_paisa
        text target_date
        text status
    }
    recurring_expenses {
        int id PK
        int user_id FK
        text name
        int amount_paisa
        text category
        text frequency
        text start_date
        text next_due_date
        int is_active
    }
    user_memory {
        int id PK
        int user_id FK
        text memory_type "profile | preference | budget_preference"
        text key "unique per user"
        text value
        text value_type
        text source "user | agent"
    }
    pending_actions {
        text id PK "random 32-hex"
        int user_id FK
        text action_type
        int target_id
        text summary
        text status
        text expires_at
    }
```

Every table also has `created_at` and `updated_at`. Triggers keep `updated_at` current.

## Tables

| Table | Purpose | Memory type |
|---|---|---|
| `users` | Accounts. The password is stored only as an Argon2id hash. | — |
| `sessions` | Login tokens, stored as SHA-256 hashes. Logout revokes a token instantly. | — |
| `expenses` | **Actual transactions**, the source of truth for every total and report | Financial records |
| `budgets` | Monthly limits, either overall (`'Overall'`) or per category | Long-term |
| `financial_goals` | Savings targets, monthly savings, spending-reduction goals | Long-term |
| `recurring_expenses` | Templates (rent, internet). **Not** transactions. | Long-term |
| `user_memory` | Preferences and profile facts, e.g. `monthly_income` | Long-term |
| `pending_actions` | Destructive actions waiting for human approval (used in Phase 9) | — |
| `password_resets` | Forgotten passwords: the emailed one-time code (Argon2id hash only) | — |
| `admin_log` | What each administrator did, when and to which account. Never any amounts. | — |

The spec lists six tables. `password_resets` and `admin_log` were added with the administrator account; `sessions` and
`pending_actions` were added for the agreed token login and for the
human-in-the-loop requirement. Short-term (conversation) memory is **not** stored in these tables. It lives in the
LangGraph checkpointer (Phase 8), which keeps conversation history separate from persistent memory.

## Key design decisions

| Decision | Why |
|---|---|
| Money stored as **integer paisa** (`Rs. 850.50 → 85050`) | Floats cause rounding errors (`0.1 + 0.2 ≠ 0.3`). Integer sums are exact. The API still accepts and returns rupees. |
| `CHECK (amount_paisa > 0)` | A negative or zero expense is rejected even if application code has a bug (adversarial test 4). |
| `CHECK (date(x) IS x)` | Rejects `2026-02-30`, `17/12/2026` and `yesterday`. `IS` is used instead of `=` because `date()` returns NULL for garbage, and a NULL CHECK would silently pass. **Our tests caught this bug.** |
| Category `CHECK (... IN 12 values)` | The LLM cannot invent a category. `tests/test_database.py` keeps it in sync with `models.Category`. |
| Partial unique index on active budgets `(user, month, category) WHERE is_active = 1` | Prevents duplicate budgets. A correction ("actually Rs. 12,000") becomes an **upsert** that updates the existing row. |
| `UNIQUE (user_id, key)` on `user_memory` | One value per fact. Corrections update the row instead of adding a contradictory one. |
| `idempotency_key` unique per user | A double-clicked Save or an agent retry cannot create a duplicate transaction. |
| Unique `(recurring_id, transaction_date)` | A recurring bill can be recorded only once per due date. |
| `ON DELETE CASCADE` on every `user_id` | Deleting an account removes all of that user's data. No orphan rows. |
| `PRAGMA foreign_keys = ON` per connection | SQLite does not enforce foreign keys unless asked on each connection. |
| WAL journal mode | The API can read while another request writes. |
| Parameterised queries only (`?`) | Prevents SQL injection. The LLM never writes SQL. |
| `with transaction(conn):` | Multi-step writes either fully commit or fully roll back (tested). |

## Monthly income (agreed decision)

Monthly income is stored as a long-term memory entry, not a column:

| memory_type | key | value | value_type |
|---|---|---|---|
| `profile` | `monthly_income` | `95000.00` | `amount` |

A correction runs `INSERT … ON CONFLICT (user_id, key) DO UPDATE`, so there is always exactly one value.

## Authentication flow (agreed decision)

1. `POST /api/auth/register` validates the input with Pydantic, hashes the password with Argon2id and returns 201
   (409 if the email exists).
2. `POST /api/auth/login` verifies the password and returns a random 256-bit token (`secrets.token_urlsafe(32)`).
   The database stores only `sha256(token)`, with a 12-hour expiry (`SESSION_TTL_HOURS`).
3. Each protected request sends `Authorization: Bearer <token>`. `api/deps.py → get_current_user` looks up the
   hash, checks expiry and revocation, and returns the user. **The user's identity never comes from the request body.**
4. `POST /api/auth/logout` sets `revoked_at`, and the token is dead immediately.

5. **Forgotten password:** `POST /api/auth/forgot-password` emails a one-time code to the account;
   `POST /api/auth/reset-password` spends it (once, 30 minutes, 5 tries) and
   revokes every session of the account.
6. **Admin routes** use `api/deps.py → get_admin`, which reads the role from the database on every request.

A wrong password and an unknown email return the same 401 message from the login endpoint. The separate, rate-limited
`POST /api/auth/check-email` does say whether an address is registered, because the login and sign-up pages show it.
