import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import MemoryFormModal from '../components/memory/MemoryFormModal.jsx'
import useNotice from '../hooks/useNotice.js'
import { getMemoryContext, listMemory, requestForgetMemory } from '../services/memoryService.js'
import { getErrorMessage } from '../services/api.js'
import { formatDate } from '../utils/format.js'

const SECTIONS = [
  { title: 'Your financial profile', types: ['profile'], blurb: 'Facts that help the assistant judge budgets and savings.' },
  { title: 'Preferences', types: ['preference', 'budget_preference'], blurb: 'How you like PaisaPal to work for you.' },
]

const ALSO = [
  { key: 'budgets_this_month', label: 'Budgets this month', to: '/budgets' },
  { key: 'active_goals', label: 'Active goals', to: '/goals' },
  { key: 'active_recurring', label: 'Recurring expenses', to: '/recurring' },
  { key: 'expenses_recorded', label: 'Transactions', to: '/expenses' },
]

function MemoryRow({ label, description, item, onSet, onEdit, onForget, busy }) {
  return (
    <li className="flex flex-col gap-2 py-4 sm:flex-row sm:items-center sm:gap-4">
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-ink">{label}</p>
        {item ? (
          <p className="mt-0.5 text-xs text-mute">
            Saved by {item.source === 'agent' ? 'the assistant' : 'you'} · updated {formatDate(item.updated_at.slice(0, 10))}
          </p>
        ) : (
          description && <p className="mt-0.5 text-xs text-mute">{description}</p>
        )}
      </div>
      {item ? (
        <>
          <p className="font-semibold tabular-nums text-ink sm:max-w-xs sm:text-right">{item.display_value}</p>
          <div className="flex gap-1">
            <button type="button" className="btn-ghost" onClick={onEdit} aria-label={`Correct ${label}`}>
              <Icon name="pencil" className="h-4 w-4" />
            </button>
            <button type="button" className="btn-ghost hover:bg-negative-pale hover:text-negative-deep" disabled={busy}
              onClick={onForget} aria-label={`Forget ${label}`}>
              <Icon name="trash" className="h-4 w-4" />
            </button>
          </div>
        </>
      ) : (
        <button type="button" className="btn-outline py-1.5 text-sm" onClick={onSet} aria-label={`Set ${label}`}>
          <Icon name="plus" className="h-4 w-4" /> Set
        </button>
      )}
    </li>
  )
}

export default function Memory() {
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [form, setForm] = useState(null)       // { spec?, item? }
  const [approval, setApproval] = useState(null)
  const [busyId, setBusyId] = useState(null)
  const [preview, setPreview] = useState({ open: false, text: '', loading: false, error: '' })
  const { notice, show, clear } = useNotice()

  useEffect(() => {
    let active = true
    listMemory()
      .then((data) => active && setState({ loading: false, data, error: '' }))
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [reloadKey])

  function reload(message) {
    if (message) show(message)
    setState((s) => ({ ...s, loading: true }))
    setPreview((p) => ({ ...p, open: false, text: '' }))
    setReloadKey((k) => k + 1)
  }

  async function forget(item) {
    setBusyId(item.id)
    try {
      setApproval((await requestForgetMemory(item.id)).approval)
    } catch (err) {
      show(getErrorMessage(err), 'negative')
    } finally {
      setBusyId(null)
    }
  }

  async function togglePreview() {
    if (preview.open) return setPreview((p) => ({ ...p, open: false }))
    setPreview({ open: true, text: '', loading: true, error: '' })
    try {
      const { text } = await getMemoryContext()
      setPreview({ open: true, text, loading: false, error: '' })
    } catch (err) {
      setPreview({ open: true, text: '', loading: false, error: getErrorMessage(err) })
    }
  }

  const data = state.data
  const byKey = Object.fromEntries((data?.items ?? []).map((m) => [m.key, m]))
  const customs = (data?.items ?? []).filter((m) => m.is_custom)
  const specFor = (key) => data?.catalog.find((s) => s.key === key)

  return (
    <>
      <PageHeader
        eyebrow="You"
        title="Memory"
        description="What PaisaPal remembers about you between sessions. Correct anything, or ask it to forget."
        actions={
          <button type="button" className="btn-primary" onClick={() => setForm({})} disabled={!data}>
            <Icon name="plus" className="h-5 w-5" /> Add a note
          </button>
        }
      />
      <Notice notice={notice} onDismiss={clear} />

      {state.error ? (
        <div className="card text-center" role="alert">
          <p className="text-sm text-negative-deep">{state.error}</p>
          <button type="button" className="btn-outline mt-4" onClick={() => reload()}>Try again</button>
        </div>
      ) : !data ? (
        <div className="card"><Spinner className="justify-center py-16" label="Loading memory…" /></div>
      ) : (
        <div className={`grid gap-6 lg:grid-cols-3 transition-opacity ${state.loading ? 'opacity-50' : ''}`} aria-busy={state.loading}>
          <div className="space-y-6 lg:col-span-2">
            {SECTIONS.map((section) => {
              const specs = data.catalog.filter((s) => section.types.includes(s.memory_type))
              const extra = section.types.includes('preference') ? customs : []
              return (
                <section key={section.title} className="card" aria-labelledby={`h-${section.types[0]}`}>
                  <h2 id={`h-${section.types[0]}`} className="text-lg font-semibold text-ink">{section.title}</h2>
                  <p className="mt-1 text-sm text-body">{section.blurb}</p>
                  <ul className="mt-2 divide-y divide-sage">
                    {specs.map((spec) => (
                      <MemoryRow key={spec.key} label={spec.label} description={spec.description} item={byKey[spec.key]}
                        busy={busyId === byKey[spec.key]?.id}
                        onSet={() => setForm({ spec })} onEdit={() => setForm({ spec, item: byKey[spec.key] })}
                        onForget={() => forget(byKey[spec.key])} />
                    ))}
                    {extra.map((item) => (
                      <MemoryRow key={item.id} label={item.label} item={item} busy={busyId === item.id}
                        onEdit={() => setForm({ item })} onForget={() => forget(item)} />
                    ))}
                  </ul>
                  {section.types.includes('preference') && (
                    <button type="button" className="btn-ghost mt-2 text-sm" onClick={() => setForm({})}>
                      <Icon name="plus" className="h-4 w-4" /> Add a note
                    </button>
                  )}
                </section>
              )
            })}

            <section className="card" aria-labelledby="h-preview">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 id="h-preview" className="text-lg font-semibold text-ink">What the assistant will see</h2>
                  <p className="mt-1 text-sm text-body">The exact summary PaisaPal gives the AI assistant about you, built from your records.</p>
                </div>
                <button type="button" className="btn-outline py-2 text-sm" onClick={togglePreview} aria-expanded={preview.open}>
                  {preview.open ? 'Hide' : 'Show'}
                </button>
              </div>
              {preview.open && (
                <div className="mt-4">
                  {preview.loading ? <Spinner label="Building summary…" /> : preview.error ? (
                    <p className="text-sm text-negative-deep" role="alert">{preview.error}</p>
                  ) : (
                    <pre className="overflow-x-auto whitespace-pre-wrap rounded-2xl neu-inset-sm p-4 text-xs leading-relaxed text-ink">{preview.text}</pre>
                  )}
                </div>
              )}
            </section>
          </div>

          <aside className="space-y-6">
            <section className="card" aria-labelledby="h-also">
              <h2 id="h-also" className="text-lg font-semibold text-ink">Also remembered</h2>
              <p className="mt-1 text-sm text-body">Kept in their own tables and managed on their own pages.</p>
              <ul className="mt-3 space-y-1">
                {ALSO.map((a) => (
                  <li key={a.key}>
                    <Link to={a.to} className="flex items-center justify-between rounded-2xl px-3 py-2.5 hover:bg-sage">
                      <span className="text-sm text-body">{a.label}</span>
                      <span className="font-semibold tabular-nums text-ink">{data.overview[a.key]}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card" aria-labelledby="h-how">
              <h2 id="h-how" className="text-lg font-semibold text-ink">How memory works</h2>
              <ul className="mt-3 space-y-3 text-sm text-body">
                <li><span className="font-semibold text-ink">Long-term:</span> the facts on this page, your budgets, goals and recurring expenses. Saved in the database and kept after a restart.</li>
                <li><span className="font-semibold text-ink">Short-term:</span> the current chat with the assistant. Kept in server memory only while the conversation is active, and cleared when you log out.</li>
                <li><span className="font-semibold text-ink">One fact, one entry:</span> saying something again updates it instead of creating a copy.</li>
                <li><span className="font-semibold text-ink">Never stored:</span> passwords, PINs, card, CNIC or bank account numbers, and full chat transcripts.</li>
                <li><span className="font-semibold text-ink">Private:</span> only you can see your memory. Forgetting something always asks you first.</li>
              </ul>
              <p className="mt-4 text-xs text-mute">{data.used} of {data.limit} memory slots used.</p>
            </section>
          </aside>
        </div>
      )}

      {form && (
        <MemoryFormModal spec={form.spec ?? (form.item ? specFor(form.item.key) : undefined)} item={form.item}
          onClose={() => setForm(null)} onSaved={(res) => { setForm(null); reload(res.message) }} />
      )}
      {approval && (
        <ApprovalDialog approval={approval} confirmLabel="Forget it"
          warning="PaisaPal will no longer remember this."
          onCancel={() => { setApproval(null); show('Cancelled. Nothing was forgotten.') }}
          onDone={(res) => { setApproval(null); reload(res.message) }} />
      )}
    </>
  )
}
