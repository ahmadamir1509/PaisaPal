import { useEffect, useState } from 'react'
import { getTotals } from '../../services/expenseService.js'
import { getErrorMessage } from '../../services/api.js'
import { formatPKR } from '../../utils/format.js'

const PERIODS = [
  { value: 'daily', label: 'Daily', hint: 'Last 30 days' },
  { value: 'weekly', label: 'Weekly', hint: 'Last 12 weeks' },
  { value: 'monthly', label: 'Monthly', hint: 'Last 12 months' },
]

/** Spending per day/week/month, from GET /api/expenses/totals (calculated by the backend). */
export default function TotalsPanel({ refreshKey }) {
  const [period, setPeriod] = useState('daily')
  const [state, setState] = useState({ loading: true, data: null, error: '' })

  useEffect(() => {
    let active = true
    getTotals(period)
      .then((data) => active && setState({ loading: false, data, error: '' }))
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [period, refreshKey])

  const buckets = state.data?.buckets ?? []
  const max = Math.max(...buckets.map((b) => b.total), 0)
  const hint = PERIODS.find((p) => p.value === period).hint

  return (
    <section className="card" aria-labelledby="totals-title">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="eyebrow">Spending totals</p>
          <h2 id="totals-title" className="mt-1 text-2xl font-semibold text-ink">
            {state.data ? formatPKR(state.data.grand_total) : '—'}
          </h2>
          <p className="text-sm text-mute">{hint}</p>
        </div>
        <div className="inline-flex rounded-full neu-inset-sm p-1" role="tablist" aria-label="Period">
          {PERIODS.map((p) => (
            <button
              key={p.value}
              type="button"
              role="tab"
              aria-selected={period === p.value}
              onClick={() => {
                setState((s) => ({ ...s, loading: true }))
                setPeriod(p.value)
              }}
              className={`rounded-full px-4 py-1.5 text-sm font-semibold transition-colors ${
                period === p.value ? 'neu-sm text-ink' : 'text-body hover:text-ink'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {state.error && (
        <p className="mt-4 rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
          {state.error}
        </p>
      )}

      {!state.error && (
        <div
          className={`mt-6 flex h-40 items-end gap-1 transition-opacity ${state.loading ? 'opacity-40' : ''}`}
          aria-label={`${hint} spending bars`}
        >
          {buckets.map((b) => (
            <div key={b.period_start} className="group relative flex h-full flex-1 flex-col justify-end">
              <div
                className={`w-full rounded-t-md ${b.total > 0 ? 'bg-brand group-hover:bg-brand-active' : 'bg-sage'}`}
                style={{ height: max > 0 && b.total > 0 ? `${Math.max((b.total / max) * 100, 3)}%` : '3px' }}
              />
              <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 hidden -translate-x-1/2 whitespace-nowrap rounded-lg bg-ink px-3 py-1.5 text-xs text-canvas group-hover:block">
                <span className="font-semibold">{formatPKR(b.total)}</span> · {b.label} · {b.count} txn
              </div>
            </div>
          ))}
        </div>
      )}
      {buckets.length > 0 && (
        <div className="mt-2 flex justify-between text-xs text-mute">
          <span>{buckets[0].label}</span>
          <span>{buckets[buckets.length - 1].label}</span>
        </div>
      )}
    </section>
  )
}
