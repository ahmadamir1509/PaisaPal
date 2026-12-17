-- =====================================================================
-- PaisaPal SQLite schema  (schema version 2)
--
-- Executed automatically by database/db.py on application start-up.
-- Every statement uses IF NOT EXISTS, so running it again is harmless.
--
-- Conventions
--   * Money is stored as INTEGER paisa (Rs. 850.50 -> 85050). Integers avoid
--     floating-point rounding errors such as 0.1 + 0.2 = 0.30000000000000004.
--   * Dates are 'YYYY-MM-DD' text; timestamps are ISO-8601 UTC text.
--     CHECK (date(x) IS x) rejects impossible dates such as 2026-02-30,
--     because SQLite normalises them to a different value. IS (not =) is used
--     because date() returns NULL for garbage, and a NULL CHECK would pass.
--   * Every user-owned table has user_id -> users(id) ON DELETE CASCADE.
--   * Rows store created_at / updated_at; triggers keep updated_at current.
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. users : one row per registered account
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    email           TEXT    NOT NULL UNIQUE COLLATE NOCASE
                            CHECK (length(email) BETWEEN 3 AND 254 AND email LIKE '%_@_%'),
    full_name       TEXT    NOT NULL CHECK (length(trim(full_name)) BETWEEN 1 AND 100),
    password_hash   TEXT    NOT NULL CHECK (length(password_hash) > 20),   -- Argon2id hash, never the password
    currency        TEXT    NOT NULL DEFAULT 'PKR' CHECK (length(currency) = 3),
    role            TEXT    NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin')),   -- sign-up can only create 'user'
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),             -- 0 = disabled by an admin
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- ---------------------------------------------------------------------
-- 2. sessions : login tokens (only a SHA-256 hash of the token is stored)
--    Logging out sets revoked_at, so the token stops working immediately.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      TEXT    NOT NULL UNIQUE CHECK (length(token_hash) = 64),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at      TEXT    NOT NULL,
    last_used_at    TEXT,
    revoked_at      TEXT,
    CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- ---------------------------------------------------------------------
-- 3. recurring_expenses : templates such as rent or internet.
--    These are NOT transactions. A real expense row is created only after
--    the user confirms an occurrence (source = 'recurring').
--    (Created before expenses because expenses references it.)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recurring_expenses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    amount_paisa    INTEGER NOT NULL CHECK (amount_paisa > 0),
    category        TEXT    NOT NULL CHECK (category IN (
                        'Food','Groceries','Transport','Shopping','Bills','Healthcare',
                        'Education','Entertainment','Rent','Utilities','Savings','Other')),
    frequency       TEXT    NOT NULL CHECK (frequency IN ('daily','weekly','monthly','yearly')),
    start_date      TEXT    NOT NULL CHECK (date(start_date) IS start_date),
    next_due_date   TEXT    NOT NULL CHECK (date(next_due_date) IS next_due_date),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (next_due_date >= start_date)
);
-- No two ACTIVE recurring items with the same name for one user
CREATE UNIQUE INDEX IF NOT EXISTS uq_recurring_active_name
    ON recurring_expenses(user_id, name COLLATE NOCASE) WHERE is_active = 1;
CREATE INDEX IF NOT EXISTS idx_recurring_user_due ON recurring_expenses(user_id, is_active, next_due_date);

-- ---------------------------------------------------------------------
-- 4. expenses : actual financial transactions (the source of truth for
--    every total, budget calculation and report)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS expenses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount_paisa     INTEGER NOT NULL CHECK (amount_paisa > 0),          -- negative / zero rejected
    category         TEXT    NOT NULL CHECK (category IN (
                         'Food','Groceries','Transport','Shopping','Bills','Healthcare',
                         'Education','Entertainment','Rent','Utilities','Savings','Other')),
    description      TEXT    NOT NULL DEFAULT '' CHECK (length(description) <= 500),
    transaction_date TEXT    NOT NULL CHECK (date(transaction_date) IS transaction_date),
    transaction_type TEXT    NOT NULL DEFAULT 'expense' CHECK (transaction_type IN ('expense','income')),
    source           TEXT    NOT NULL DEFAULT 'manual' CHECK (source IN ('manual','agent','recurring')),
    recurring_id     INTEGER REFERENCES recurring_expenses(id) ON DELETE SET NULL,
    idempotency_key  TEXT    CHECK (idempotency_key IS NULL OR length(idempotency_key) BETWEEN 8 AND 100),
    created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (source <> 'recurring' OR recurring_id IS NOT NULL)
);
-- Idempotency: the same request (e.g. a double-clicked Save or an agent retry)
-- carries the same key and cannot create a second row. NULL keys are allowed.
CREATE UNIQUE INDEX IF NOT EXISTS uq_expenses_idempotency
    ON expenses(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
-- A recurring item can be recorded at most once per due date
CREATE UNIQUE INDEX IF NOT EXISTS uq_expenses_recurring_occurrence
    ON expenses(recurring_id, transaction_date) WHERE recurring_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_expenses_user_date     ON expenses(user_id, transaction_date);
CREATE INDEX IF NOT EXISTS idx_expenses_user_category ON expenses(user_id, category, transaction_date);

-- ---------------------------------------------------------------------
-- 5. budgets : monthly limits, overall ('Overall') or per category
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS budgets (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month            TEXT    NOT NULL CHECK (
                         month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
                         AND CAST(substr(month, 6, 2) AS INTEGER) BETWEEN 1 AND 12),
    category         TEXT    NOT NULL CHECK (category IN ('Overall',
                         'Food','Groceries','Transport','Shopping','Bills','Healthcare',
                         'Education','Entertainment','Rent','Utilities','Savings','Other')),
    amount_paisa     INTEGER NOT NULL CHECK (amount_paisa >= 0),          -- 0 allowed, handled safely in Python
    alert_thresholds TEXT    NOT NULL DEFAULT '[75,90,100]' CHECK (json_valid(alert_thresholds)),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
-- Only ONE active budget per user + month + category.
-- "Actually my grocery budget is Rs. 12,000" therefore UPDATES the existing row.
CREATE UNIQUE INDEX IF NOT EXISTS uq_budgets_active
    ON budgets(user_id, month, category) WHERE is_active = 1;

-- ---------------------------------------------------------------------
-- 6. financial_goals
--    savings_target     : "Save Rs. 50,000 for a laptop"     -> target_amount_paisa
--    monthly_savings    : "Save Rs. 10,000 every month"       -> target_amount_paisa
--    spending_reduction : "Reduce shopping expenses by 20%"   -> target_percent + category
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS financial_goals (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id              INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name                 TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    goal_type            TEXT    NOT NULL CHECK (goal_type IN ('savings_target','monthly_savings','spending_reduction')),
    target_amount_paisa  INTEGER CHECK (target_amount_paisa IS NULL OR target_amount_paisa > 0),
    target_percent       REAL    CHECK (target_percent IS NULL OR (target_percent > 0 AND target_percent <= 100)),
    category             TEXT    CHECK (category IS NULL OR category IN (
                             'Food','Groceries','Transport','Shopping','Bills','Healthcare',
                             'Education','Entertainment','Rent','Utilities','Savings','Other')),
    current_amount_paisa INTEGER NOT NULL DEFAULT 0 CHECK (current_amount_paisa >= 0),
    target_date          TEXT    CHECK (target_date IS NULL OR date(target_date) IS target_date),
    status               TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active','completed','cancelled')),
    created_at           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (
        (goal_type = 'spending_reduction' AND target_percent IS NOT NULL AND category IS NOT NULL)
        OR
        (goal_type <> 'spending_reduction' AND target_amount_paisa IS NOT NULL)
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_goals_active_name
    ON financial_goals(user_id, name COLLATE NOCASE) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_goals_user_status ON financial_goals(user_id, status);

-- ---------------------------------------------------------------------
-- 7. user_memory : long-term preferences and profile facts.
--    One row per (user, key). A correction ("actually my income is ...")
--    is an UPDATE of that row (upsert), never a duplicate.
--    Example: key 'monthly_income', memory_type 'profile', value_type 'amount'.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_memory (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    memory_type  TEXT    NOT NULL CHECK (memory_type IN ('profile','preference','budget_preference')),
    key          TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z0-9_]*' AND length(key) <= 60),
    value        TEXT    NOT NULL CHECK (length(trim(value)) BETWEEN 1 AND 500),
    value_type   TEXT    NOT NULL DEFAULT 'text' CHECK (value_type IN ('text','amount','number','date','boolean')),
    source       TEXT    NOT NULL DEFAULT 'user' CHECK (source IN ('user','agent')),
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (user_id, key)
);

-- ---------------------------------------------------------------------
-- 8. pending_actions : human-in-the-loop approvals (used from Phase 9).
--    A destructive action is stored here first and runs only after the
--    user approves this exact row before expires_at.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pending_actions (
    id            TEXT    PRIMARY KEY CHECK (length(id) = 32),            -- random hex id
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action_type   TEXT    NOT NULL CHECK (action_type IN (
                      'delete_expense','delete_memory','delete_goal',
                      'delete_recurring','deactivate_recurring','delete_budget','delete_user')),
    target_id     INTEGER NOT NULL,
    summary       TEXT    NOT NULL CHECK (length(summary) <= 500),        -- what the user is approving
    payload       TEXT    NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),
    status        TEXT    NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending','approved','rejected','expired','executed','failed')),
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at    TEXT    NOT NULL,
    resolved_at   TEXT,
    CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_pending_user_status ON pending_actions(user_id, status);

-- ---------------------------------------------------------------------
-- 9. password_resets : forgotten passwords. A one-time code is emailed ('issued') and
--    then spent ('used'). Only an Argon2id hash of the code is stored.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS password_resets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status        TEXT    NOT NULL DEFAULT 'requested' CHECK (status IN ('requested','issued','used','cancelled')),
    code_hash     TEXT,
    attempts      INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at    TEXT,
    resolved_at   TEXT,
    CHECK (status <> 'issued' OR (code_hash IS NOT NULL AND expires_at IS NOT NULL))
);
-- At most one open request or code per user
CREATE UNIQUE INDEX IF NOT EXISTS uq_password_resets_open
    ON password_resets(user_id) WHERE status IN ('requested','issued');

-- ---------------------------------------------------------------------
-- 10. admin_log : what administrators did, and to whom. Never any amounts.
--     target_email is kept as text so the line survives deleting the user.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS admin_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action         TEXT    NOT NULL CHECK (action IN ('viewed_records','enabled_user','disabled_user',
                               'created_reset_code','dismissed_reset','deleted_user')),
    target_user_id INTEGER,
    target_email   TEXT,
    created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- ---------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_users_updated AFTER UPDATE ON users
BEGIN UPDATE users SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;

CREATE TRIGGER IF NOT EXISTS trg_expenses_updated AFTER UPDATE ON expenses
BEGIN UPDATE expenses SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;

CREATE TRIGGER IF NOT EXISTS trg_budgets_updated AFTER UPDATE ON budgets
BEGIN UPDATE budgets SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;

CREATE TRIGGER IF NOT EXISTS trg_goals_updated AFTER UPDATE ON financial_goals
BEGIN UPDATE financial_goals SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;

CREATE TRIGGER IF NOT EXISTS trg_recurring_updated AFTER UPDATE ON recurring_expenses
BEGIN UPDATE recurring_expenses SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;

CREATE TRIGGER IF NOT EXISTS trg_memory_updated AFTER UPDATE ON user_memory
BEGIN UPDATE user_memory SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = NEW.id; END;
