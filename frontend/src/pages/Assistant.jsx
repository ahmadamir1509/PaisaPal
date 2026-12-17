import { useCallback, useEffect, useRef, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import {
  deleteConversation,
  getConversation,
  listConversations,
  newId,
  rememberConversationId,
  savedConversationId,
  sendMessage,
} from '../services/agentService.js'
import { getErrorMessage } from '../services/api.js'

const EXAMPLES = [
  'I spent Rs. 850 on groceries today.',
  'How much have I spent this month?',
  'Set my overall budget to Rs. 60,000.',
  'How is my budget looking?',
  'Give me my weekly report.',
  'What do you remember about me?',
]

const STATUS = {
  needs_clarification: { label: 'Needs your answer', tone: 'bg-warning-pale text-warning-deep' },
  awaiting_approval: { label: 'Waiting for your confirmation', tone: 'bg-brand-pale text-brand-deep' },
  failed: { label: 'Not done', tone: 'bg-negative-pale text-negative-deep' },
  unsupported: { label: "Can't help with that", tone: 'bg-sage-strong text-ink' },
}

const TOOL_NAMES = {
  add_expense: 'Recorded transaction',
  update_expense: 'Updated expense',
  delete_expense: 'Prepared deletion',
  get_expense_history: 'Read expenses',
  get_spending_totals: 'Calculated totals',
  calculate_budget: 'Calculated budget',
  set_budget: 'Set budget',
  update_budget: 'Updated budget',
  manage_financial_goals: 'Goals',
  manage_recurring_expenses: 'Recurring expenses',
  generate_weekly_report: 'Weekly report',
  manage_memory: 'Memory',
  gather_facts: 'Read your figures',
  cancel_approval: 'Cancelled request',
}

function ToolChips({ calls }) {
  if (!calls?.length) return null
  return (
    <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="What the assistant did">
      {calls.map((c, i) => {
        const ok = c.status === 'success' || c.status === 'approval_required' || c.status === 'duplicate'
        return (
          <li key={i} title={c.message}
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${ok ? 'bg-sage-strong text-ink' : 'bg-negative-pale text-negative-deep'}`}>
            <Icon name={ok ? 'check' : 'alert'} className="h-3 w-3" />
            {TOOL_NAMES[c.tool] ?? c.tool}
            {!ok && ` (${c.status.replace('_', ' ')})`}
          </li>
        )
      })}
    </ul>
  )
}

function Bubble({ m, onChoose, onReview, busy }) {
  if (m.role === 'user') {
    return (
      <li className="flex justify-end">
        <p className="max-w-[85%] whitespace-pre-line rounded-3xl rounded-br-lg bg-brand px-4 py-2.5 text-sm text-on-brand neu-sm">{m.content}</p>
      </li>
    )
  }
  const status = STATUS[m.status]
  return (
    <li className="flex justify-start">
      <div className={`max-w-[90%] rounded-3xl rounded-bl-lg px-4 py-3 text-sm ${m.error ? 'bg-negative-pale' : 'neu-sm'}`}>
        {status && !m.error && (
          <span className={`mb-1.5 inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${status.tone}`}>{status.label}</span>
        )}
        <p className={`whitespace-pre-line ${m.error ? 'text-negative-deep' : 'text-ink'}`} role={m.error ? 'alert' : undefined}>
          {m.content}
        </p>
        <ToolChips calls={m.tool_calls} />
        {m.candidates?.length > 0 && (
          <div className="mt-3 flex flex-col gap-1.5">
            {m.candidates.map((c, i) => (
              <button key={c.id ?? i} type="button" disabled={busy} onClick={() => onChoose(i + 1)}
                className="press rounded-2xl px-3 py-2 text-left text-sm text-ink hover:bg-brand-pale disabled:opacity-60">
                <span className="font-semibold">{i + 1}.</span> {c.label}
              </button>
            ))}
          </div>
        )}
        {m.approval && (
          <button type="button" className="btn-outline mt-3 py-1.5 text-sm" onClick={() => onReview(m.approval)}>
            Review and confirm
          </button>
        )}
        {m.retry && (
          <button type="button" className="btn-outline mt-3 py-1.5 text-sm" disabled={busy} onClick={m.retry}>
            <Icon name="refresh" className="h-4 w-4" /> Try again
          </button>
        )}
      </div>
    </li>
  )
}

export default function Assistant() {
  const [conversationId, setConversationId] = useState(() => savedConversationId() || newId())
  const [messages, setMessages] = useState([])
  const [conversations, setConversations] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [loadingHistory, setLoadingHistory] = useState(true)
  const [approval, setApproval] = useState(null)
  const [historyKey, setHistoryKey] = useState(0)
  const endRef = useRef(null)
  const inputRef = useRef(null)

  const refreshList = useCallback(() => {
    listConversations().then(setConversations).catch(() => {})
  }, [])

  // Load the open conversation (short-term memory lives on the server for this login session).
  useEffect(() => {
    let active = true
    rememberConversationId(conversationId)
    getConversation(conversationId)
      .then((c) => {
        if (!active) return
        const msgs = c.messages.map((m) => ({ ...m }))
        if (c.open_approval) {
          const last = [...msgs].reverse().find((m) => m.role === 'assistant')
          if (last) last.approval = c.open_approval
        }
        setMessages(msgs)
      })
      .catch(() => active && setMessages([])) // 404: a new, empty conversation
      .finally(() => active && setLoadingHistory(false))
    refreshList()
    return () => {
      active = false
    }
  }, [conversationId, historyKey, refreshList])

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [messages, busy])

  async function send(message, messageId = newId()) {
    const clean = message.trim()
    if (!clean || busy || loadingHistory) return // never send before the history has loaded (it would overwrite)
    setBusy(true)
    setText('')
    // Drop an earlier failed attempt of this same message (retry), then show the user's message.
    setMessages((ms) => [...ms.filter((m) => m.messageId !== messageId), { role: 'user', content: clean, messageId }])
    try {
      const r = await sendMessage({ message: clean, conversationId, messageId })
      // Older "Review and confirm" buttons are replaced by the newest state.
      setMessages((ms) => [
        ...ms.map(({ approval: _a, ...m }) => m),
        {
          role: 'assistant',
          content: r.reply,
          status: r.status,
          tool_calls: r.tool_calls,
          candidates: r.status === 'needs_clarification' ? r.data?.candidates : null,
          approval: r.status === 'awaiting_approval' ? r.data?.approval : null,
        },
      ])
      if (r.status === 'awaiting_approval' && r.data?.approval) setApproval(r.data.approval)
      refreshList()
    } catch (err) {
      setMessages((ms) => [
        ...ms,
        { role: 'assistant', error: true, messageId, content: getErrorMessage(err), retry: () => send(clean, messageId) },
      ])
    } finally {
      setBusy(false)
      inputRef.current?.focus()
    }
  }

  function onSubmit(e) {
    e.preventDefault()
    send(text)
  }

  function onKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send(text)
    }
  }

  function openConversation(id) {
    if (id === conversationId) return
    setApproval(null)
    setLoadingHistory(true)
    setConversationId(id)
  }

  function startNew() {
    setMessages([])
    openConversation(newId())
  }

  async function remove(id) {
    await deleteConversation(id).catch(() => {})
    if (id === conversationId) startNew()
    else refreshList()
  }

  // The server writes the real outcome (done / cancelled / expired) into the conversation: reload it.
  function afterApproval() {
    setApproval(null)
    setHistoryKey((k) => k + 1)
  }

  return (
    <>
      <PageHeader
        eyebrow="Ask PaisaPal"
        title="AI Assistant"
        description="Record expenses, check budgets and ask about your money in plain language. Every number comes from your own records."
        actions={
          <button type="button" className="btn-primary" onClick={startNew} disabled={busy}>
            <Icon name="plus" className="h-4 w-4" /> New chat
          </button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
        <aside className="card order-2 h-fit lg:order-1" aria-label="Conversations">
          <h2 className="font-display text-lg font-bold text-ink">This session</h2>
          <p className="mt-1 text-xs text-mute">Chats are kept until you log out. Facts you want kept live in Memory.</p>
          {conversations.length === 0 ? (
            <p className="mt-4 text-sm text-body">No conversations yet.</p>
          ) : (
            <ul className="mt-4 space-y-1">
              {conversations.map((c) => (
                <li key={c.conversation_id} className="group flex items-center gap-1">
                  <button type="button" onClick={() => openConversation(c.conversation_id)} disabled={busy}
                    aria-current={c.conversation_id === conversationId ? 'true' : undefined}
                    className={`min-w-0 flex-1 truncate rounded-xl px-3 py-2 text-left text-sm ${c.conversation_id === conversationId ? 'neu-inset-sm font-semibold text-ink' : 'text-body hover:bg-sage'}`}>
                    {c.title}
                  </button>
                  <button type="button" className="btn-ghost p-1.5" onClick={() => remove(c.conversation_id)}
                    aria-label={`Delete conversation ${c.title}`} disabled={busy}>
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <section className="card order-1 flex min-h-[32rem] flex-col p-0 lg:order-2" aria-label="Chat">
          <div className="flex-1 overflow-y-auto p-4 sm:p-6" style={{ maxHeight: '60vh' }}>
            {loadingHistory ? (
              <p className="text-sm text-body">Loading conversation…</p>
            ) : messages.length === 0 ? (
              <div className="py-6 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-pale">
                  <Icon name="chat" className="h-6 w-6 text-brand-deep" />
                </div>
                <h2 className="mt-4 font-display text-xl font-bold text-ink">How can I help with your money today?</h2>
                <p className="mx-auto mt-1 max-w-md text-sm text-body">
                  I ask when something is unclear, and I never delete anything without your confirmation.
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-3">
                  {EXAMPLES.map((ex) => (
                    <button key={ex} type="button" className="press rounded-full px-4 py-2 text-sm text-ink hover:bg-brand-pale"
                      onClick={() => send(ex)} disabled={busy}>
                      {ex}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <ol className="space-y-5" aria-live="polite">
                {messages.map((m, i) => (
                  <Bubble key={i} m={m} busy={busy} onChoose={(n) => send(String(n))} onReview={setApproval} />
                ))}
              </ol>
            )}
            {busy && (
              <p className="mt-3 flex items-center gap-2 text-sm text-body" role="status">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-sage-strong border-t-ink" aria-hidden="true" />
                PaisaPal is thinking…
              </p>
            )}
            <div ref={endRef} />
          </div>

          <form onSubmit={onSubmit} className="flex items-end gap-3 border-t border-sage-strong p-4 sm:px-6">
            <label htmlFor="agent-input" className="sr-only">Message</label>
            <textarea id="agent-input" ref={inputRef} rows={1} maxLength={1000} value={text}
              onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown}
              placeholder="e.g. Paid Rs. 250 for a rickshaw yesterday"
              className="input max-h-32 min-h-[2.75rem] flex-1 resize-none" />
            <button type="submit" className="btn-primary" disabled={busy || loadingHistory || !text.trim()}>Send</button>
          </form>
        </section>
      </div>

      {approval && (
        <ApprovalDialog
          approval={approval}
          onDone={afterApproval}
          onCancel={afterApproval}
        />
      )}
    </>
  )
}
