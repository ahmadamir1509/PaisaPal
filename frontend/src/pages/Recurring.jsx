import { useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import RecurringFormModal from '../components/recurring/RecurringFormModal.jsx'
import RecordModal from '../components/recurring/RecordModal.jsx'
import useNotice from '../hooks/useNotice.js'
import { listRecurring, requestDeactivateRecurring, skipOccurrence, updateRecurring } from '../services/recurringService.js'
import { getErrorMessage } from '../services/api.js'
import { DUE_STATE_STYLES, FREQUENCIES } from '../utils/constants.js'
import { formatDate, formatPKR } from '../utils/format.js'

const freqLabel = (f) => FREQUENCIES.find((x) => x.value === f)?.label ?? f

function DueLabel({ item }) {
  const style = DUE_STATE_STYLES[item.due_state]
  let text = style.label
  if (item.due_state === 'overdue') text = `Overdue · ${-item.days_until_due}d`
  if (item.due_state === 'upcoming') text = item.days_until_due === 1 ? 'Tomorrow' : `In ${item.days_until_due} days`
  return <span className={`badge ${style.badge}`}>{text}</span>
}

function Stat({ label, value }) {
  return (
    <div className="card">
      <p className="eyebrow">{label}</p>
      <p className="mt-2 text-2xl font-semibold tabular-nums text-ink">{value}</p>
    </div>
  )
}

export default function Recurring() {
  const [showStopped, setShowStopped] = useState(false)
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [form, setForm] = useState(null)        // { item? }
  const [recording, setRecording] = useState(null)
  const [approval, setApproval] = useState(null)
  const [busyId, setBusyId] = useState(null)
  const { notice, show, clear } = useNotice()

  useEffect(() => {
    let active = true
    listRecurring(showStopped)
      .then((data) => active && setState({ loading: false, data, error: '' }))
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [showStopped, reloadKey])

  function reload(message, tone) {
    if (message) show(message, tone)
    setState((s) => ({ ...s, loading: true }))
    setReloadKey((k) => k + 1)
  }

  async function run(id, fn) {
    setBusyId(id)
    try {
      const res = await fn()
      if (res?.approval) setApproval(res.approval)
      else reload(res.message)
    } catch (err) {
      show(getErrorMessage(err), 'negative')
    } finally {
      setBusyId(null)
    }
  }

  const items = state.data?.items ?? []
  const due = items.filter((i) => i.due_state === 'overdue' || i.due_state === 'due_today')
  const activeCount = items.filter((i) => i.is_active).length

  return (
    <>
      <PageHeader
        eyebrow="Plan"
        title="Recurring"
        description="Rent, bills and subscriptions. PaisaPal reminds you when they are due and records them only after you confirm."
        actions={
          <button type="button" className="btn-primary" onClick={() => setForm({})}>
            <Icon name="plus" className="h-5 w-5" /> Add recurring
          </button>
        }
      />
      <Notice notice={notice} onDismiss={clear} />

      {state.error ? (
        <div className="card text-center" role="alert">
          <p className="text-sm text-negative-deep">{state.error}</p>
          <button type="button" className="btn-outline mt-4" onClick={() => reload()}>Try again</button>
        </div>
      ) : !state.data ? (
        <div className="card"><Spinner className="justify-center py-16" label="Loading recurring expenses…" /></div>
      ) : (
        <div className={`space-y-6 transition-opacity ${state.loading ? 'opacity-50' : ''}`} aria-busy={state.loading}>
          <div className="grid gap-6 sm:grid-cols-3">
            <Stat label="Active" value={activeCount} />
            <Stat label="Per month (approx.)" value={formatPKR(state.data.monthly_total)} />
            <Stat label="Due now" value={due.length} />
          </div>

          {due.length > 0 && (
            <section className="card" aria-labelledby="due-title">
              <div className="flex items-center gap-2">
                <Icon name="alert" className="h-5 w-5 text-warning-deep" />
                <h2 id="due-title" className="text-lg font-semibold text-ink">Due now: please confirm</h2>
              </div>
              <p className="mt-1 text-sm text-body">Record what you actually paid, or skip it. Nothing is recorded automatically.</p>
              <ul className="mt-4 space-y-3">
                {due.map((i) => (
                  <li key={i.id} className="flex flex-col gap-3 rounded-2xl neu-inset-sm p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold text-ink">{i.name}</p>
                        <DueLabel item={i} />
                        {i.missed_occurrences > 1 && (
                          <span className="text-xs text-body">{i.missed_occurrences} payments waiting</span>
                        )}
                      </div>
                      <p className="mt-0.5 text-sm text-body">
                        {formatPKR(i.amount)} · {i.category} · due {formatDate(i.next_due_date)}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button type="button" className="btn-ghost neu-sm" disabled={busyId === i.id}
                        onClick={() => run(i.id, () => skipOccurrence(i.id))}>
                        Skip
                      </button>
                      <button type="button" className="btn-primary py-2" disabled={busyId === i.id} onClick={() => setRecording(i)}>
                        Record {formatPKR(i.amount)}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="card" aria-labelledby="all-title">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="all-title" className="text-lg font-semibold text-ink">All recurring expenses</h2>
              <label className="flex cursor-pointer items-center gap-2 text-sm text-body">
                <input type="checkbox" className="h-4 w-4 accent-ink" checked={showStopped}
                  onChange={(e) => { setState((s) => ({ ...s, loading: true })); setShowStopped(e.target.checked) }} />
                Show stopped
              </label>
            </div>

            {items.length === 0 ? (
              <div className="flex flex-col items-center py-12 text-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-full neu-inset-sm"><Icon name="repeat" className="h-6 w-6" /></span>
                <h3 className="mt-4 text-lg font-semibold text-ink">No recurring expenses yet</h3>
                <p className="mt-1 max-w-sm text-sm text-body">Add rent, internet or subscriptions to get a reminder when they are due.</p>
              </div>
            ) : (
              <ul className="mt-4 divide-y divide-sage">
                {items.map((i) => (
                  <li key={i.id} className={`flex flex-col gap-3 py-4 sm:flex-row sm:items-center ${i.is_active ? '' : 'opacity-60'}`}>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold text-ink">{i.name}</p>
                        <span className="badge bg-sage text-ink">{i.category}</span>
                        <DueLabel item={i} />
                      </div>
                      <p className="mt-0.5 text-sm text-body">
                        {freqLabel(i.frequency)}
                        {i.is_active && <> · next {formatDate(i.next_due_date)}</>}
                        {i.frequency !== 'monthly' && <span className="text-mute"> · ≈ {formatPKR(i.monthly_equivalent)}/month</span>}
                      </p>
                    </div>
                    <p className="text-lg font-semibold tabular-nums text-ink sm:w-36 sm:text-right">{formatPKR(i.amount)}</p>
                    <div className="flex gap-1 sm:w-28 sm:justify-end">
                      {i.is_active ? (
                        <>
                          <button type="button" className="btn-ghost" onClick={() => setForm({ item: i })} aria-label={`Edit ${i.name}`}>
                            <Icon name="pencil" className="h-4 w-4" />
                          </button>
                          <button type="button" className="btn-ghost hover:bg-negative-pale hover:text-negative-deep" disabled={busyId === i.id}
                            onClick={() => run(i.id, () => requestDeactivateRecurring(i.id))} aria-label={`Stop ${i.name}`}>
                            <Icon name="trash" className="h-4 w-4" />
                          </button>
                        </>
                      ) : (
                        <button type="button" className="btn-ghost" disabled={busyId === i.id}
                          onClick={() => run(i.id, () => updateRecurring(i.id, { is_active: true }))}>
                          Re-activate
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {form && (
        <RecurringFormModal item={form.item} onClose={() => setForm(null)} onSaved={(res) => { setForm(null); reload(res.message) }} />
      )}
      {recording && (
        <RecordModal item={recording} onClose={() => setRecording(null)} onSaved={(res) => { setRecording(null); reload(res.message) }} />
      )}
      {approval && (
        <ApprovalDialog approval={approval} confirmLabel="Stop recurring"
          warning="It will stop reminding you. You can re-activate it later."
          onCancel={() => { setApproval(null); show('Cancelled. Nothing was changed.') }}
          onDone={(res) => { setApproval(null); reload(res.message) }} />
      )}
    </>
  )
}
