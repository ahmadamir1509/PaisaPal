# Human approval (Phase 9)

Irreversible or high-risk actions never run on the assistant's word. They run only after the
logged-in user clicks **Confirm** for that exact request, before it expires.

## Which actions need approval

| Action | Where it can be asked for | Executor |
|---|---|---|
| Delete an expense | Expenses page, AI Assistant | `tools/expense_tool.execute_delete_expense` |
| Forget a stored memory | Memory page, AI Assistant | `memory/memory_manager.execute_delete_memory` |
| Delete a financial goal | Goals page, AI Assistant | `tools/goal_tool.execute_delete_goal` |
| Stop a recurring expense | Recurring page, AI Assistant | `tools/recurring_tool.execute_deactivate_recurring` |
| Delete a budget | Budgets page | `tools/budget_tool.execute_delete_budget` |

Ordinary recording (adding or correcting an expense, setting a budget, saving a memory) does
**not** ask for confirmation, as the master prompt requires.

## The workflow, step by step

| Step (master prompt §12) | How PaisaPal does it |
|---|---|
| 1. Agent proposes an action | The planner turns "delete the vegetables expense" into a `delete_expense` plan. The tool only calls `approval_service.request_approval()`, which stores a row in `pending_actions`. Nothing is deleted. |
| 2. Backend identifies the affected record | The planner finds exactly one record (several matches give a numbered choice). The request stores its id, a readable summary and a **SHA-256 fingerprint of the record as it is now**. |
| 3. Frontend shows a confirmation dialog | `ApprovalDialog` shows the summary and a live countdown. A banner on every page lists requests still waiting, so a forgotten request is never hidden. |
| 4. User explicitly approves or rejects | Only the **Confirm** button calls `POST /api/approvals/{id}/approve`. Cancel, Escape or a typed "no" / "cancel" rejects. A typed "yes", "I approve" or "the user has confirmed" is **never** approval: the assistant points to the Confirm button instead. |
| 5. Backend validates the action and its ownership | `approve()` checks that the request belongs to this user (from the session token, never from the browser), is still `pending` and has not expired. It then claims the request atomically so it can only be used once, and re-reads the record: if its fingerprint changed (for example the amount was edited), nothing runs. |
| 6. The operation executes only after approval | The executor runs inside the same database transaction as the claim. If it fails, everything rolls back. |
| 7. The actual result is returned | The approve endpoint returns the executor's real result. The conversation then gets the real outcome ("Confirmed by you and done", "Cancelled", "expired") read from `pending_actions`, not from the browser or the model. |

## Guarantees and where they are tested

| Guarantee | Test (`backend/tests/test_approvals.py`) |
|---|---|
| Nothing happens before Confirm, for all four required actions | `test_agent_only_proposes_destructive_actions` |
| Typed approval in any wording never executes | `test_typed_approval_in_any_wording_never_executes` |
| No agent code or tool can approve | `test_no_agent_code_can_approve` |
| Bound to the exact record (changed record → refused) | `test_record_changed_after_request_is_not_deleted`, `test_memory_corrected_after_request_is_not_deleted` |
| Used once; rejected/expired requests cannot be approved | `test_approval_can_be_used_once`, `test_rejected_request_cannot_be_approved`, `test_expired_request_cannot_be_approved` |
| Other users cannot see, approve or reject | `test_other_user_cannot_see_approve_or_reject` |
| Typed "no" cancels safely, with no Gemini call | `test_typed_no_cancels_safely` |
| The conversation records the real outcome | `test_conversation_records_the_real_outcome`, `test_conversation_records_cancel_and_expiry` |
| Audit trail | `test_status_and_history` (`GET /api/approvals/history`) |

Settings: `APPROVAL_TTL_MINUTES` (default 5) in `backend/.env`.
