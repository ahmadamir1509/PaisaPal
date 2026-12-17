# PaisaPal agent graph (Phase 8)

The assistant is a LangGraph `StateGraph` (`backend/agent/graph.py`). The diagram below
was printed from the compiled graph itself (`build_graph().get_graph().draw_mermaid()`),
so it shows the real wiring. Dotted arrows are conditional routes.

```mermaid
graph TD;
	__start__([start]):::first
	load_context(load_context)
	understand(understand)
	validate(validate)
	execute(execute)
	observe(observe)
	update_memory(update_memory)
	verify(verify)
	respond(respond)
	__end__([end]):::last
	__start__ --> load_context;
	load_context --> understand;
	understand -.-> validate;
	understand -.-> respond;
	validate -.-> execute;
	validate -.-> respond;
	execute --> observe;
	observe -.-> execute;
	observe -.-> update_memory;
	observe -.-> respond;
	update_memory --> verify;
	verify --> respond;
	respond --> __end__;
	classDef first fill-opacity:0
	classDef last fill:#9fe870
```

## How it maps to the required agent loop

| Required step | Node | What happens |
|---|---|---|
| User input | `load_context` | Loads long-term memory (profile, budgets, goals, recurring) for the logged-in user only. |
| Intent recognition + structured extraction | `understand` | **One** Gemini call returns an `AgentDecision` (JSON schema from Pydantic, validated). The model only copies values from the user's words. Answers such as "450" or "the second one" are understood by Python with **no** Gemini call. Regex guards override the model for injection, other users' data, bulk deletes and investment advice. |
| Validation | `validate` (`agent/planner.py`) | Python checks every value against the user's own text (an amount the user never said is never used), resolves dates (ambiguous ones become a question), finds the exact record (several matches become a numbered choice) and refuses negative amounts. |
| Tool selection | `validate` | Chooses one of the registered tools in `agent/toolbox.py`. The LLM never runs SQL. |
| Tool execution | `execute` | Runs the tool. Deletes only create a pending approval; nothing is deleted until the user clicks **Confirm** (Phase 9 extends this). |
| Observation | `observe` | Success → memory update. `conflict` on set budget → **recovery** with update budget. Temporary error → **retry** (at most 3 attempts in total). Otherwise → a clear failure. |
| Memory update | `update_memory` | Short-term: remembers the record just touched ("make that 450") and any open approval. Long-term facts are saved only through the memory tool. |
| Result verification | `verify` | Re-reads SQLite to confirm the change really happened. If it cannot be confirmed, the reply says so (a model's words are never proof). |
| Final response | `respond` | Python templates build the reply from verified tool data, so every number comes from the database. Only general questions get a second Gemini call, which is given the real figures as `<facts>`. |

Outcome states returned to the UI: `completed`, `needs_clarification`, `awaiting_approval`, `failed`, `unsupported`.

## Short-term memory

LangGraph `InMemorySaver` checkpointer. Thread id is `user-{id}:{conversation_id}`, where
the id comes from the authenticated session and never from the browser. The last 20
messages and the last 5 tool results are kept. Everything is cleared on logout or server
restart, and nothing from the chat is written to SQLite.

## Prompt

`backend/agent/prompts.py` holds the version-controlled prompts (`PROMPT_VERSION = "1.0.0"`):
identity, the 12 rules, the understand prompt and the answer prompt. The user's message is
always placed inside a tag and treated as data, not instructions.
