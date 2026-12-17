import { useCallback, useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import BudgetAlerts from '../components/budgets/BudgetAlerts.jsx'
import BudgetFormModal from '../components/budgets/BudgetFormModal.jsx'
import CategoryBudgetList from '../components/budgets/CategoryBudgetList.jsx'
import OverallBudgetCard from '../components/budgets/OverallBudgetCard.jsx'
import { copyBudgets, getBudgetSummary, listBudgets, requestDeleteBudget } from '../services/budgetService.js'
import { getErrorMessage } from '../services/api.js'
import { addMonths, currentMonth, formatMonth } from '../utils/format.js'
import { OVERALL } from '../utils/constants.js'

function MonthSwitcher({ month, onChange }) {
  const isCurrent = month === currentMonth()
  return (
    <div className="flex items-center gap-1 rounded-full p-1 neu-sm">
      <button type="button" className="btn-ghost px-2" onClick={() => onChange(addMonths(month, -1))} aria-label="Previous month">
        <Icon name="chevronLeft" className="h-5 w-5" />
      </button>
      <span className="min-w-36 text-center text-sm font-semibold text-ink" aria-live="polite">
        {formatMonth(month)}
      </span>
      <button type="button" className="btn-ghost px-2" onClick={() => onChange(addMonths(month, 1))} aria-label="Next month">
        <Icon name="chevronRight" className="h-5 w-5" />
      </button>
      {!isCurrent && (
        <button type="button" className="btn-ghost text-xs" onClick={() => onChange(currentMonth())}>
          Today
        </button>
      )}
    </div>
  )
}

export default function Budgets() {
  const [month, setMonth] = useState(currentMonth)
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [form, setForm] = useState(null) // null | { budget?, preset? }
  const [approval, setApproval] = useState(null)
  const [notice, setNotice] = useState(null)
  const [prevHasBudgets, setPrevHasBudgets] = useState(false)

  useEffect(() => {
    let active = true
    getBudgetSummary(month)
      .then(async (data) => {
        const empty = data.overall.source === 'none'
        // Offer "copy from last month" only when this month is empty and last month has budgets
        const prev = empty ? await listBudgets(addMonths(month, -1)).catch(() => ({ items: [] })) : { items: [] }
        if (!active) return
        setPrevHasBudgets(prev.items.length > 0)
        setState({ loading: false, data, error: '' })
      })
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [month, reloadKey])

  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 5000)
    return () => clearTimeout(t)
  }, [notice])

  const reload = useCallback((message, tone = 'positive') => {
    if (message) setNotice({ message, tone })
    setState((s) => ({ ...s, loading: true }))
    setReloadKey((k) => k + 1)
  }, [])

  function changeMonth(next) {
    setState((s) => ({ ...s, loading: true }))
    setMonth(next)
  }

  async function startDelete(budgetId) {
    try {
      const res = await requestDeleteBudget(budgetId)
      setApproval(res.approval)
    } catch (err) {
      setNotice({ message: getErrorMessage(err), tone: 'negative' })
    }
  }

  async function copyFromPrevious() {
    try {
      const res = await copyBudgets(addMonths(month, -1), month)
      reload(res.message)
    } catch (err) {
      setNotice({ message: getErrorMessage(err), tone: 'negative' })
    }
  }

  const data = state.data
  const o = data?.overall
  const taken = data ? [...data.categories.map((c) => c.category), ...(o.source === 'overall' ? [OVERALL] : [])] : []
  const overallBudget = o?.budget_id
    ? { id: o.budget_id, category: OVERALL, amount: o.amount, alert_thresholds: o.alert_thresholds }
    : null

  return (
    <>
      <PageHeader
        eyebrow="Plan"
        title="Budgets"
        description="Set monthly limits and see what is left. Every figure is calculated from your recorded expenses."
        actions={<MonthSwitcher month={month} onChange={changeMonth} />}
      />

      <Notice notice={notice} onDismiss={() => setNotice(null)} />

      {state.error ? (
        <div className="card text-center" role="alert">
          <p className="text-sm text-negative-deep">{state.error}</p>
          <button type="button" className="btn-outline mt-4" onClick={() => reload()}>
            Try again
          </button>
        </div>
      ) : !data ? (
        <div className="card">
          <Spinner className="justify-center py-16" label="Calculating your budgets…" />
        </div>
      ) : (
        <div className={`space-y-6 transition-opacity ${state.loading ? 'opacity-50' : ''}`} aria-busy={state.loading}>
          {o.source === 'none' && prevHasBudgets && (
            <div className="flex flex-col gap-3 rounded-2xl bg-brand-pale p-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-brand-deep">
                You had budgets in {formatMonth(addMonths(month, -1))}. Reuse them for {formatMonth(month)}?
              </p>
              <button type="button" className="btn-outline shrink-0 py-2" onClick={copyFromPrevious}>
                Copy last month's budgets
              </button>
            </div>
          )}

          <BudgetAlerts alerts={data.alerts} />

          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
            <div className="space-y-6">
              <OverallBudgetCard
                summary={data}
                onSetOverall={() => setForm({ preset: { category: OVERALL } })}
                onEdit={() => setForm({ budget: overallBudget })}
                onDelete={() => startDelete(o.budget_id)}
              />
              {data.notes.length > 0 && (
                <ul className="space-y-1 px-2 text-sm text-body">
                  {data.notes.map((n) => (
                    <li key={n}>• {n}</li>
                  ))}
                </ul>
              )}
            </div>
            <CategoryBudgetList
              items={data.categories}
              unbudgeted={data.unbudgeted}
              onAdd={() => setForm({})}
              onSetFor={(category) => setForm({ preset: { category } })}
              onEdit={(c) => setForm({ budget: { id: c.budget_id, category: c.category, amount: c.amount, alert_thresholds: c.alert_thresholds } })}
              onDelete={(c) => startDelete(c.budget_id)}
            />
          </div>
        </div>
      )}

      {form && (
        <BudgetFormModal
          month={month}
          budget={form.budget}
          preset={form.preset}
          taken={taken}
          onClose={() => setForm(null)}
          onSaved={(res) => {
            setForm(null)
            reload(res.message)
          }}
        />
      )}

      {approval && (
        <ApprovalDialog
          approval={approval}
          confirmLabel="Delete budget"
          onCancel={() => {
            setApproval(null)
            setNotice({ message: 'Deletion cancelled. Nothing was changed.', tone: 'positive' })
          }}
          onDone={(res) => {
            setApproval(null)
            reload(res.message)
          }}
        />
      )}
    </>
  )
}
