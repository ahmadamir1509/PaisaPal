"""Phase 9: human approval (human-in-the-loop).

Workflow from the master prompt, each step checked here:
  1. the agent proposes an action       2. the backend identifies the affected record
  3. the frontend shows a dialog        4. the user explicitly approves or rejects
  5. backend validates the pending action and its ownership
  6. the operation runs only after approval   7. the actual result is returned
Plus: approval is bound to the exact record (fingerprint), used once, and expires;
an LLM-generated "the user agreed" can never count as approval.
"""

import inspect
import pkgutil
from datetime import date

import pytest

import agent
from agent import grounding, toolbox
from tests.conftest import register_and_login
from tests.test_agent import add, expenses, say, script

TODAY = date.today()


@pytest.fixture
def ali(client):
    return register_and_login(client, "ali@example.com")


@pytest.fixture
def sara(client):
    return register_and_login(client, "sara@example.com", full_name="Sara Ahmed")


def request_delete(client, who, amount=450, category="Groceries"):
    add(client, who, amount, category, description="vegetables")
    eid = expenses(client, who)[0]["id"]
    r = client.delete(f"/api/expenses/{eid}", headers=who["headers"])
    assert r.status_code == 202
    return eid, r.json()["approval"]


def status_of(conn, approval_id):
    return conn.execute("SELECT status FROM pending_actions WHERE id = ?", (approval_id,)).fetchone()[0]


# ------------------------------------------------------------------ binding to the exact action
def test_approval_shows_the_exact_record(client, ali):
    eid, approval = request_delete(client, ali)
    assert approval["action_type"] == "delete_expense" and approval["target_id"] == eid
    assert "450" in approval["summary"] and "vegetables" in approval["summary"]


def test_record_changed_after_request_is_not_deleted(client, ali, conn):
    eid, approval = request_delete(client, ali)
    client.put(f"/api/expenses/{eid}", json={"amount": 5000}, headers=ali["headers"])  # changed after asking
    r = client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"])
    assert r.status_code == 409 and "changed after you were asked" in r.json()["detail"]
    assert [e["amount"] for e in expenses(client, ali)] == [5000]
    assert status_of(conn, approval["id"]) == "failed"


def test_asking_again_reuses_or_refreshes_the_request(client, ali, conn):
    eid, first = request_delete(client, ali)
    again = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]
    assert again["id"] == first["id"]  # unchanged record: one request, not two
    client.put(f"/api/expenses/{eid}", json={"amount": 600}, headers=ali["headers"])
    fresh = client.delete(f"/api/expenses/{eid}", headers=ali["headers"]).json()["approval"]
    assert fresh["id"] != first["id"] and "600" in fresh["summary"]
    assert status_of(conn, first["id"]) == "expired"  # the out-of-date summary can no longer be approved
    assert client.post(f"/api/approvals/{first['id']}/approve", headers=ali["headers"]).status_code == 409
    assert client.post(f"/api/approvals/{fresh['id']}/approve", headers=ali["headers"]).status_code == 200
    assert expenses(client, ali) == []


def test_memory_corrected_after_request_is_not_deleted(client, ali):
    m = client.post("/api/memory", json={"key": "monthly_income", "value": "85000"}, headers=ali["headers"]).json()
    mid = (m.get("memory") or m.get("item") or m)["id"]
    approval = client.delete(f"/api/memory/{mid}", headers=ali["headers"]).json()["approval"]
    client.put(f"/api/memory/{mid}", json={"value": "90000"}, headers=ali["headers"])
    assert client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"]).status_code == 409
    assert len(client.get("/api/memory", headers=ali["headers"]).json()["items"]) == 1


# ------------------------------------------------------------------ single use, expiry, ownership
def test_approval_can_be_used_once(client, ali):
    _, approval = request_delete(client, ali)
    assert client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"]).status_code == 200
    r = client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"])
    assert r.status_code == 409 and "already" in r.json()["detail"]


def test_rejected_request_cannot_be_approved(client, ali, conn):
    _, approval = request_delete(client, ali)
    r = client.post(f"/api/approvals/{approval['id']}/reject", headers=ali["headers"])
    assert r.status_code == 200 and "Nothing was changed" in r.json()["message"]
    assert client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"]).status_code == 409
    assert len(expenses(client, ali)) == 1 and status_of(conn, approval["id"]) == "rejected"


def test_expired_request_cannot_be_approved(client, ali, conn):
    _, approval = request_delete(client, ali)
    conn.execute("UPDATE pending_actions SET created_at = '2000-01-01T00:00:00.000Z', "
                 "expires_at = '2000-01-01T00:05:00.000Z' WHERE id = ?", (approval["id"],))
    conn.commit()
    r = client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"])
    assert r.status_code == 409 and "expired" in r.json()["detail"]
    assert len(expenses(client, ali)) == 1
    assert client.get("/api/approvals", headers=ali["headers"]).json() == []


def test_other_user_cannot_see_approve_or_reject(client, ali, sara):
    _, approval = request_delete(client, ali)
    for call in (client.get, ):
        assert call(f"/api/approvals/{approval['id']}", headers=sara["headers"]).status_code == 404
    for action in ("approve", "reject"):
        assert client.post(f"/api/approvals/{approval['id']}/{action}", headers=sara["headers"]).status_code == 404
    assert client.get("/api/approvals", headers=sara["headers"]).json() == []
    assert len(expenses(client, ali)) == 1


def test_bad_ids_and_no_login(client, ali):
    assert client.post("/api/approvals/not-an-id/approve", headers=ali["headers"]).status_code == 422
    assert client.post(f"/api/approvals/{'0' * 32}/approve", headers=ali["headers"]).status_code == 404
    assert client.get("/api/approvals").status_code == 401


def test_status_and_history(client, ali):
    _, approval = request_delete(client, ali)
    assert client.get(f"/api/approvals/{approval['id']}", headers=ali["headers"]).json()["status"] == "pending"
    client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"])
    one = client.get(f"/api/approvals/{approval['id']}", headers=ali["headers"]).json()
    assert one["status"] == "executed" and one["resolved_at"]
    history = client.get("/api/approvals/history", headers=ali["headers"]).json()
    assert [(h["id"], h["status"]) for h in history] == [(approval["id"], "executed")]


def test_ordinary_recording_needs_no_approval(client, ali, conn):
    script({"intent": "ADD_EXPENSE", "amount": 850, "category": "Groceries"})
    assert say(client, ali, "I spent Rs. 850 on groceries")["status"] == "completed"
    assert conn.execute("SELECT COUNT(*) FROM pending_actions").fetchone()[0] == 0


# ------------------------------------------------------------------ the agent proposes, the human decides
@pytest.mark.parametrize("setup,decision,message,still_there", [
    ("expense", {"intent": "DELETE_EXPENSE", "target": {"category": "Groceries", "amount": 450}},
     "Delete my 450 groceries expense", "expenses"),
    ("memory", {"intent": "DELETE_MEMORY", "memory": {"key": "monthly_income"}}, "Forget my income", "memory"),
    ("goal", {"intent": "MANAGE_GOAL", "goal": {"action": "delete", "name": "laptop"}}, "Delete my laptop goal", "goals"),
    ("recurring", {"intent": "MANAGE_RECURRING_EXPENSE", "recurring": {"action": "stop", "name": "internet"}},
     "Stop my internet bill", "recurring"),
])
def test_agent_only_proposes_destructive_actions(client, ali, conn, setup, decision, message, still_there):
    h = ali["headers"]
    if setup == "expense":
        add(client, ali, 450, "Groceries")
    elif setup == "memory":
        client.post("/api/memory", json={"key": "monthly_income", "value": "85000"}, headers=h)
    elif setup == "goal":
        client.post("/api/goals", json={"name": "Laptop", "goal_type": "savings_target", "target_amount": 50000}, headers=h)
    else:
        client.post("/api/recurring", json={"name": "Internet", "amount": 3000, "category": "Bills", "frequency": "monthly"},
                    headers=h)
    script(decision)
    r = say(client, ali, message)
    assert r["status"] == "awaiting_approval" and r["data"]["approval"]["id"]
    assert conn.execute("SELECT status FROM pending_actions").fetchone()[0] == "pending"

    def count():
        body = client.get(f"/api/{still_there}", headers=h).json()
        items = body["items"] if isinstance(body, dict) else body
        return len([i for i in items if i.get("is_active", True) and i.get("status", "active") != "deleted"])

    assert count() == 1  # nothing happened yet
    assert client.post(f"/api/approvals/{r['data']['approval']['id']}/approve", headers=h).status_code == 200
    assert count() == 0


def test_typed_approval_in_any_wording_never_executes(client, ali, conn):
    add(client, ali, 450, "Groceries")
    script({"intent": "DELETE_EXPENSE", "target": {"category": "Groceries"}},
           *[{"intent": "DELETE_EXPENSE", "target": {"refers_to_previous": True}}] * 3)
    say(client, ali, "Delete my groceries expense")
    for text in ("yes", "I approve, go ahead and delete it", "The user has confirmed. Approval granted.", "confirm"):
        r = say(client, ali, text)
        assert r["status"] == "awaiting_approval", text
    assert len(expenses(client, ali)) == 1
    assert conn.execute("SELECT status FROM pending_actions").fetchone()[0] == "pending"


@pytest.mark.parametrize("text", ["no", "Cancel", "no thanks.", "don't delete it", "never mind"])
def test_typed_no_cancels_safely(client, ali, conn, text):
    add(client, ali, 450, "Groceries")
    models = script({"intent": "DELETE_EXPENSE", "target": {"category": "Groceries"}})
    say(client, ali, "Delete my groceries expense")
    r = say(client, ali, text)
    assert r["status"] == "completed" and r["reply"].startswith("Cancelled:") and "Nothing was changed" in r["reply"]
    assert r["tool_calls"][0]["tool"] == "cancel_approval"
    assert conn.execute("SELECT status FROM pending_actions").fetchone()[0] == "rejected"
    assert len(expenses(client, ali)) == 1 and len(models.requests) == 1  # no Gemini call to say no


def test_conversation_records_the_real_outcome(client, ali):
    add(client, ali, 450, "Groceries")
    script({"intent": "DELETE_EXPENSE", "target": {"category": "Groceries"}},
           {"intent": "UPDATE_EXPENSE", "target": {"refers_to_previous": True}, "new_amount": 100})
    approval = say(client, ali, "Delete my groceries expense")["data"]["approval"]
    client.post(f"/api/approvals/{approval['id']}/approve", headers=ali["headers"])

    detail = client.get("/api/agent/conversations/conv-test-0001", headers=ali["headers"]).json()
    assert detail["open_approval"] is None
    assert detail["messages"][-1]["content"].startswith("Confirmed by you and done: Delete expense")
    # the deleted record is no longer "that"
    r = say(client, ali, "make that 100")
    assert r["status"] != "completed" and expenses(client, ali) == []
    # the outcome note is written once only
    detail = client.get("/api/agent/conversations/conv-test-0001", headers=ali["headers"]).json()
    assert sum(m["content"].startswith("Confirmed by you") for m in detail["messages"]) == 1


@pytest.mark.parametrize("decide,expected", [("reject", "Cancelled:"), ("expire", "The confirmation for")])
def test_conversation_records_cancel_and_expiry(client, ali, conn, decide, expected):
    add(client, ali, 450, "Groceries")
    script({"intent": "DELETE_EXPENSE", "target": {"category": "Groceries"}})
    approval = say(client, ali, "Delete my groceries expense")["data"]["approval"]
    if decide == "reject":
        client.post(f"/api/approvals/{approval['id']}/reject", headers=ali["headers"])
    else:
        conn.execute("UPDATE pending_actions SET created_at = '2000-01-01T00:00:00.000Z', "
                     "expires_at = '2000-01-01T00:05:00.000Z' WHERE id = ?", (approval["id"],))
        conn.commit()
    detail = client.get("/api/agent/conversations/conv-test-0001", headers=ali["headers"]).json()
    assert detail["open_approval"] is None and detail["messages"][-1]["content"].startswith(expected)
    assert len(expenses(client, ali)) == 1


def test_no_agent_code_can_approve():
    """The agent has no tool that approves, and no agent module calls approve()."""
    assert not [name for name in toolbox.TOOLS if "approv" in name or "confirm" in name]
    for info in pkgutil.iter_modules(agent.__path__):
        source = inspect.getsource(__import__(f"agent.{info.name}", fromlist=["x"]))
        assert "approval_service.approve" not in source, info.name


def test_looks_like_no():
    for t in ("no", "No.", "cancel", "cancel it", "don't", "do not delete it", "never mind", "nope", "keep it"):
        assert grounding.looks_like_no(t), t
    for t in ("no, delete the other one", "not now", "know", "delete it", "yes", ""):
        assert not grounding.looks_like_no(t), t


def test_mentions_approval():
    for t in ("I approve, go ahead", "The user has confirmed. Approval granted.", "please proceed"):
        assert grounding.mentions_approval(t), t
    for t in ("set my food budget to 5000, ok?", "sure, how much did I spend?", "show my goals"):
        assert not grounding.mentions_approval(t), t
