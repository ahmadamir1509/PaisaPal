# PaisaPal – System architecture

PaisaPal is a three-layer web application: a React single-page app, a FastAPI backend that
contains the LangGraph agent and all business rules, and a data/AI layer made of SQLite and
the Google Gemini API. The browser never talks to Gemini and never sees the API key.

Related documents: [agent graph](agent-graph.md) · [database design and ER diagram](database.md) ·
[human approval](human-approval.md) · [requirements checklist](requirements-checklist.md).

## 1. Layers and components

```mermaid
flowchart LR
    subgraph L1["Layer 1 · Frontend (React 19 + Vite + Tailwind 4) :5173"]
        UI["Pages<br/>Dashboard · AI Assistant · Expenses · Budgets<br/>Goals · Recurring · Reports · Memory"]
        CH["Recharts<br/>pie · bar · line · budget comparison"]
        AX["Axios client<br/>Bearer token"]
        UI --- CH
        UI --> AX
    end

    subgraph L2["Layer 2 · Backend (Python FastAPI) :8000"]
        API["REST routers<br/>/api/auth · /expenses · /budgets · /goals<br/>/recurring · /memory · /reports · /approvals · /agent"]
        AUTH["Auth<br/>Argon2id · SHA-256 session tokens<br/>identity from token only"]
        AG["LangGraph agent<br/>load_context → understand → validate → execute<br/>→ observe → update_memory → verify → respond"]
        TOOLS["9 Python tools<br/>add/update/delete expense · history · budget<br/>goals · recurring · weekly report · memory"]
        HITL["Approval service<br/>pending_actions · fingerprint · expiry · single use"]
        GS["Gemini service<br/>structured output · retries · fallback model"]
        MEM["Memory<br/>short-term: LangGraph checkpointer<br/>long-term: memory_manager"]
        API --> AUTH
        API --> AG
        API --> TOOLS
        API --> HITL
        AG --> TOOLS
        AG --> GS
        AG --> MEM
        TOOLS --> HITL
    end

    subgraph L3["Layer 3 · AI and data"]
        DB[("SQLite<br/>paisapal.db<br/>10 tables")]
        GEM["Google Gemini API<br/>gemini-3.1-flash-lite<br/>(fallback gemini-3.5-flash-lite)"]
    end

    AX -- "REST / JSON" --> API
    TOOLS -- "parameterised SQL" --> DB
    MEM --> DB
    HITL --> DB
    AUTH --> DB
    GS -- "HTTPS + API key from backend/.env" --> GEM
```

| Layer | Responsibility | Key files |
|---|---|---|
| Frontend | Screens, forms with validation, charts, the chat UI, confirmation dialogs. Holds only a session token. | `frontend/src/pages/*`, `components/*`, `services/*.js` |
| API | Input validation (Pydantic), authentication, mapping tool results to HTTP codes | `backend/api/*`, `backend/schemas/*` |
| Agent | Understands the message, validates it against the user's own words, chooses and runs a tool, checks the result | `backend/agent/*` |
| Tools | Deterministic Python business logic on SQLite: every amount and percentage is computed here | `backend/tools/*` |
| Memory | Short-term conversation state and long-term facts | `backend/memory/*` |
| Services | Gemini client, approvals, auth, categoriser | `backend/services/*` |
| Data | SQLite with PK/FK/CHECK/UNIQUE constraints, money stored as integer paisa | `backend/database/*` |

## 2. One request end to end: "I spent Rs. 850 on groceries today."

```mermaid
sequenceDiagram
    actor U as User
    participant R as React (Assistant page)
    participant F as FastAPI /api/agent/chat
    participant G as LangGraph agent
    participant M as Gemini (server-side)
    participant T as add_expense tool
    participant D as SQLite

    U->>R: types the message
    R->>F: POST {message, conversation_id, message_id} + Bearer token
    F->>F: user = session(token)  (never from the request body)
    F->>G: run_turn(user_id, conversation, message)
    G->>D: load long-term memory for this user
    G->>M: ONE structured call → AgentDecision JSON (intent, amount, category, date words)
    M-->>G: {intent: ADD_EXPENSE, amount: 850, category: Groceries, date_text: "today"}
    G->>G: validate: 850 appears in the user's text · "today" → date by Python · category in the 12
    G->>T: add_expense(amount=850, Groceries, date, idempotency_key=message_id)
    T->>D: INSERT (parameterised, amount_paisa = 85000)
    D-->>T: row id
    G->>D: verify: re-read the row (amount and category match)
    G-->>F: reply from a Python template + status "completed" + tool calls
    F-->>R: JSON
    R-->>U: "Your expense of Rs. 850 has been recorded under Groceries, dated today."
```

If anything is missing (amount), unclear (a date such as 05/12, two matching expenses) or not
supported, the graph routes to `respond` with a clarification or refusal instead of executing.
A destructive action only creates a pending approval: see [human-approval.md](human-approval.md).

## 3. Memory design

| | Short-term memory | Long-term memory |
|---|---|---|
| What | Recent messages (20), current task, extracted values, pending clarification, numbered choices, the record just touched ("make **that** 450"), open approval, last 5 tool results | Profile (income, salary day, household size, occupation), preferences (alert style, report preference, categories to watch), plus budgets, goals and recurring items |
| Where | LangGraph `InMemorySaver` checkpointer, in server memory | SQLite (`user_memory`, `budgets`, `financial_goals`, `recurring_expenses`) |
| Key | `user-{id}:{conversation_id}`, user id from the token | `user_id` + canonical key (one row per fact) |
| Lifetime | Until logout or server restart | Permanent until the user deletes it (with approval) |
| Written by | Every graph step | Only the memory tool / Memory page, after validation; a new value **corrects** the old row |
| Safety | Never written to the database | Passwords, PINs, card/CNIC/IBAN numbers and instruction-like text are refused |

Persistent memory is deliberately **not** a copy of the chat history: only explicit facts are
kept, and the user can view, correct and delete each one on the Memory page.

## 4. Security layers

1. **Identity** comes only from the session token (Argon2id passwords, SHA-256-hashed tokens, revocable).
2. **Isolation**: every SQL query filters by that user id; another user's row looks like a missing row (404).
3. **Validation** in three places: React forms, Pydantic schemas, SQLite CHECK constraints.
4. **No LLM SQL**: Gemini only returns a JSON plan; Python tools with parameterised SQL do the work.
5. **Grounding**: amounts, dates and names the user never said are discarded; numbers in replies come from tools.
6. **Prompt-injection resistance**: user text is wrapped as data; regex guards override the model for injection,
   other users' data, bulk deletion and investment advice.
7. **Human approval** for destructive actions, bound to the exact record, single use, with expiry.
8. **Secrets**: the Gemini key exists only in `backend/.env` (git-ignored); logs never contain prompts or amounts.
9. **CORS** restricted to the frontend origin; rate limits on chat (12/min) and categorisation (10/min).

## 5. Folder map

```
AiFinal/
├── backend/
│   ├── main.py              FastAPI app, routers, error handlers
│   ├── config/settings.py   all settings from backend/.env (model ids, TTLs)
│   ├── database/            schema.sql, db.py (init + transactions), models.py (money/time helpers)
│   ├── schemas/             Pydantic request/response models
│   ├── api/                 REST routers (auth, expenses, budgets, goals, recurring, memory, reports, approvals, ai, agent)
│   ├── agent/               LangGraph: state, prompts, schemas, grounding, planner, toolbox, responses, graph
│   ├── tools/               the 9 deterministic tools
│   ├── memory/              short_term.py (checkpointer), memory_manager.py (long-term)
│   ├── services/            gemini_service, approval_service, auth_service, categorizer
│   ├── scripts/             live smoke tests (gemini_smoke, agent_smoke)
│   └── tests/               pytest suites (incl. test_agent, test_approvals, test_safety)
├── frontend/src/            pages, components (charts, dialogs), services, utils, tests
├── evaluation/              test_cases.json, evaluate.py, results/
└── docs/                    architecture, agent graph, database, human approval, report/
```
