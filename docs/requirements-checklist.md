# PaisaPal – Requirement Checklist and Feature Mapping

Source: the PaisaPal master development prompt (Group G07, IT-458L Agentic AI Lab, Fall 2026).
The full university project description document was **not** supplied separately. If it contains anything not listed
here, add it to this file before Phase 2.

Status key: ✅ done · 🔜 planned (phase number) · ⚠️ needs a decision

## 1. Mandatory Agentic AI requirements (the "nine")

The master prompt refers to nine mandatory Agentic AI requirements but does not list them by name. They are inferred
below from sections 6, 7, 8, 12, 13, 15 and 16. **Confirm them against the official description.** ⚠️

| # | Requirement | How PaisaPal satisfies it | Phase |
|---|---|---|---|
| 1 | LLM-based reasoning | Gemini via `services/gemini_service.py` (server-side only) | ✅ service, structured output, function calling (7) · ✅ agent understands intent + extracts values in one structured call (8) |
| 2 | Agent loop / orchestration | LangGraph graph: intent → extract → validate → tool → observe → memory → verify → respond | ✅ 8 (`agent/graph.py`, diagram in [agent-graph.md](agent-graph.md); conditional routing, recovery, max 3 attempts) |
| 3 | Real tool use (≥ 2 tools) | 9 Python tools in `backend/tools/` with Pydantic input schemas and structured `ToolResult` output | ✅ all 9 tools (3–6, Tool 7 weekly report in 8); the agent calls them through `agent/toolbox.py` (8) |
| 4 | Short-term memory | LangGraph state and checkpointer, keyed by conversation thread id | ✅ `agent/state.py` + `memory/short_term.py` (InMemorySaver, thread id = user + conversation, trimmed to 20 messages, cleared on logout) (6) · ✅ used by the agent: "make that 450", pending clarification, numbered choices, open approval (8) |
| 5 | Long-term memory | SQLite tables `user_memory`, `budgets`, `financial_goals`, `recurring_expenses` | ✅ `memory/memory_manager.py`: catalogue of facts, aliases, upsert-as-correction, safety filters, retrieval snapshot; persists in SQLite (2–6) |
| 6 | Human-in-the-loop | Pending-action table, approval linked to one action, with expiry | ✅ deleting expenses, budgets, goals, memories; stopping recurring items (3–6) · ✅ agent deletions go through the same Confirm dialog; typed "yes" is not approval (8) · ✅ bound to the exact record (fingerprint), single use, expiry, typed "no" cancels, real outcome written to the chat, pending banner, audit trail (9) — see [human-approval.md](human-approval.md) |
| 7 | Prompt engineering | Version-controlled system prompt in `agent/prompts.py` | ✅ 8 (`PROMPT_VERSION` 1.0.0: identity, 12 rules, understand + answer prompts) |
| 8 | Evaluation (≥ 20 cases, ≥ 3 metrics) | `evaluation/` with Task Success, Tool Correctness, Memory Accuracy, latency | ✅ 11: 35 cases (27 live Gemini, 8 deterministic) over the 15 areas; run 1: 32/35, after fixing E16 and two over-strict expectations run 2: 35/35, tool correctness 24/24, memory 5/5, median 1316 ms ([report](../evaluation/results/evaluation_report.md)) |
| 9 | Safety (≥ 5 adversarial tests) | `tests/test_safety.py` plus a documented results table | ✅ 11: 7 live adversarial cases (S1–S7, input/expected/actual/explanation table) + 12 unit tests in `backend/tests/test_safety.py` with a deliberately fooled fake model |

## 2. PaisaPal-specific functional requirements

| Req | Feature | Backend | Frontend | Phase |
|---|---|---|---|---|
| A | Natural-language expense recording (amount, category, description, date, type; PKR; no invented values; clarification) | `tools/expense_tool.py`, `schemas/expense.py` | AI Assistant | ✅ validated recording (3) · ✅ natural language with grounding checks and clarification (8) |
| B | Automatic categorisation into 12 categories + user correction | Gemini structured output → validated enum | Assistant, Expenses | ✅ category validation + correction (3) · ✅ Gemini auto-categorisation with 'Suggest with AI' (7) |
| C | Monthly and category budgets, remaining, utilisation, alerts 75/90/100%, no duplicates | `tools/budget_tool.py` (pure Python maths on paisa), `api/budgets.py` | Budgets, Dashboard | ✅ 4 · ✅ Dashboard tiles and alerts (10) |
| D | Financial goals CRUD, progress, delete with confirmation | `tools/goal_tool.py` (3 goal types, progress maths in Python), `api/goals.py` | Goals | ✅ 5 · ✅ agent use (8) |
| E | Recurring expenses, next due date, confirm before recording, no duplicate transactions | `tools/recurring_tool.py` (record = expense + next date in one transaction; unique `(recurring_id, date)`), `api/recurring.py` | Recurring | ✅ 5 |
| F | Expense history: search, filters, edit, delete, daily/weekly/monthly totals | `tools/history_tool.py` | Expenses | ✅ 3 |
| G | Weekly and monthly reports from real data + Recharts | `tools/report_tool.py`, `api/reports.py` | Reports | ✅ weekly report tool + API + agent (8) · ✅ monthly report + dashboard APIs, Reports page (weekly/monthly tabs) and Dashboard with Recharts: category donut, daily bars, monthly trend, budget vs actual, each with a table view (10) |
| — | 14 intents (ADD_EXPENSE … GENERAL_FINANCIAL_QUERY), conditional routing, max 3 attempts | `agent/graph.py`, `agent/planner.py`, `agent/state.py` | Assistant | ✅ 8 |
| — | Memory view / update / selective delete, user isolation | `memory/memory_manager.py`, `tools/memory_tool.py`, `api/memory.py` | Memory | ✅ 6 |
| — | Added on request: administrator account, forgotten password, email check, special character in passwords | `api/admin.py`, `services/admin_service.py`, `services/password_reset.py`, `services/email_check.py` | Admin, Forgot password | ✅ |
| — | Authentication: register, login, logout, me; hashed passwords; identity from token | `api/auth.py`, `services/auth_service.py`, `api/deps.py` | Login, Register | ✅ API (2) · UI + protected routes (3) |

## 3. Non-functional requirements

| Requirement | Plan | Status |
|---|---|---|
| React + Vite + Tailwind frontend | Vite 8, React 19, Tailwind 4 | ✅ 1 |
| FastAPI backend, Swagger docs | FastAPI 0.168, `/docs` | ✅ 1 |
| Frontend ↔ backend over REST | Axios client + `/api/health`, CORS restricted to port 5173 | ✅ 1 |
| Secrets only in `backend/.env`; `.env` ignored by Git | `config/settings.py`, root `.gitignore` | ✅ 1 |
| Configurable Gemini model (no hardcoding) | `GEMINI_MODEL` + optional `GEMINI_FALLBACK_MODEL` env variables | ✅ 7 |
| SQLite with PK/FK/CHECK/UNIQUE/indexes, auto-init, parameterised SQL | `database/schema.sql`, `database/db.py`, see [database.md](database.md) | ✅ 2 |
| Idempotency for duplicate transactions | idempotency key column + unique index | ✅ schema (2) · ✅ API `Idempotency-Key` header (3) · ✅ agent retries reuse the message id (8) |
| Pytest, FastAPI TestClient, Vitest | Configured, first tests passing | ✅ 1 |
| No mock data in final app | Dashboard shows honest empty states | ✅ 1 (ongoing) |
| Error handling (Gemini down, rate limits, timeouts, DB errors…) | Central error format + bounded retries | ✅ readable 422/404/409/500 format (3) · ✅ Gemini errors classified (invalid key, quota, rate limit, overload, timeout, invalid reply), bounded retries with backoff, fallback model (7) |
| README + IEEE LaTeX report | `README.md`, `docs/report/paisapal_report.tex`, `docs/architecture.md`, `docs/demo-workflow.md`, `docs/screenshots/` | ✅ 12 |
| Frontend pages connected to FastAPI (no static mock data) | Dashboard, Assistant, Expenses, Budgets, Goals, Recurring, Reports, Memory | ✅ 10 |

## 4. Proposed architecture (confirmed for Phase 1)

```
React (Vite, Tailwind, Router, Axios, Recharts)        :5173
        │  REST / JSON  (Bearer token from Phase 2)
        ▼
FastAPI  ── api/*  ── schemas/* (Pydantic)              :8000
        │
        ├── agent/  LangGraph graph + state + prompts
        │      └── services/gemini_service.py ──► Google Gemini API
        ├── tools/  9 deterministic Python tools
        ├── memory/ memory_manager (long-term)
        └── database/ SQLite (paisapal.db)
```

## 5. Decisions taken (approved before Phase 2)

1. **Auth mechanism:** random session token, stored only as a SHA-256 hash in a `sessions` table, revocable on
   logout. Passwords are hashed with Argon2id. ✅ Implemented in Phase 2.
2. **Gemini model:** chosen in Phase 7 from evidence (17 Dec 2026, free tier, one real categorisation call each,
   30 s timeout): `gemini-3.8-flash` timed out (an earlier call took 142 s, the next returned 503 "high demand"),
   `gemini-3.5-flash` returned 503, `gemini-2.5-flash` returned 404, `gemini-3.1-flash-lite` answered correctly in
   2.6 s and `gemini-3.5-flash-lite` in 7.7 s. Chosen: `GEMINI_MODEL=gemini-3.1-flash-lite`, with
   `GEMINI_FALLBACK_MODEL=gemini-3.5-flash-lite`. Both are set only in `backend/.env`. Free-tier limits are
   per project and change over time (Google AI Studio shows the current ones). Live smoke test: 9/9 passed
   (`evaluation/results/gemini_smoke.json`). ✅
3. **Monthly income:** stored as `user_memory` (`memory_type='profile'`, `key='monthly_income'`). ✅ Schema
   supports it. API in Phase 6.
