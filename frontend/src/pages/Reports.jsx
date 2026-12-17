import { useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Spinner from '../components/Spinner.jsx'
import CategoryDonut from '../components/charts/CategoryDonut.jsx'
import DailyBars from '../components/charts/DailyBars.jsx'
import TrendLine from '../components/charts/TrendLine.jsx'
import BudgetComparison from '../components/charts/BudgetComparison.jsx'
import { getMonthlyReport, getWeeklyReport } from '../services/reportService.js'
import { getErrorMessage } from '../services/api.js'
import { LEVEL_STYLES } from '../utils/constants.js'
import { addMonths, currentMonth, formatMonth, formatPKR, todayISO } from '../utils/format.js'

function Tile({ label, value, note }) {
  return (
    <div className="card">
      <p className="eyebrow">{label}</p>
      <p className="mt-2 font-display text-2xl font-extrabold tabular-nums text-ink">{value}</p>
      {note && <p className="mt-1 text-sm text-body">{note}</p>}
    </div>
  )
}

function change(pct, noun) {
  if (pct == null) return `No spending the previous ${noun} to compare with`
  if (pct === 0) return `Same as the previous ${noun}`
  return `${pct > 0 ? '▲' : '▼'} ${Math.abs(pct)}% vs the previous ${noun}`
}

function Stepper({ label, onPrev, onNext, nextDisabled }) {
  return (
    <div className="flex items-center gap-2">
      <button type="button" className="btn-outline px-3 py-1.5 text-sm" onClick={onPrev} aria-label="Previous">‹</button>
      <span className="min-w-44 text-center text-sm font-semibold text-ink" aria-live="polite">{label}</span>
      <button type="button" className="btn-outline px-3 py-1.5 text-sm" onClick={onNext} disabled={nextDisabled} aria-label="Next">›</button>
    </div>
  )
}

function useReport(load, key) {
  const [state, setState] = useState({ loading: true, data: null, error: '', key: null })
  useEffect(() => {
    let active = true
    load(key)
      .then((data) => active && setState({ loading: false, data, error: '', key }))
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err), key }))
    return () => {
      active = false
    }
  }, [load, key])
  return { ...state, loading: state.loading || state.key !== key }
}

function shiftDays(iso, days) {
  const [y, m, d] = iso.split('-').map(Number)
  return todayISO(new Date(y, m - 1, d + days))
}

function Weekly() {
  const [weekOf, setWeekOf] = useState(todayISO())
  const { loading, data: r, error } = useReport(getWeeklyReport, weekOf)
  const thisWeek = r && todayISO() >= r.week_start && todayISO() <= r.week_end
  const level = r?.budget?.level && LEVEL_STYLES[r.budget.level]
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <Stepper label={r ? r.label : '…'} onPrev={() => setWeekOf(shiftDays(weekOf, -7))}
          onNext={() => setWeekOf(shiftDays(weekOf, 7))} nextDisabled={loading || thisWeek} />
        {!thisWeek && <button type="button" className="text-sm font-semibold text-body underline" onClick={() => setWeekOf(todayISO())}>This week</button>}
      </div>
      {loading && <Spinner label="Calculating your weekly report…" />}
      {error && <p className="card text-sm text-negative-deep" role="alert">{error}</p>}
      {r && !loading && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Tile label="Spent this week" value={formatPKR(r.total_expenses)} note={change(r.previous_week.change_percent, 'week')} />
            <Tile label="Transactions" value={String(r.transactions)} note={r.total_income ? `${formatPKR(r.total_income)} income recorded` : 'Expenses and income'} />
            <Tile label="Top category" value={r.top_category ?? '—'}
              note={r.by_category[0] ? `${formatPKR(r.by_category[0].total)} · ${r.by_category[0].share}% of spending` : 'No spending this week'} />
            <Tile label={`Budget · ${formatMonth(r.budget.month)}`}
              value={r.budget.utilization == null ? 'Not set' : `${r.budget.utilization}% used`}
              note={r.budget.amount == null ? 'No budget for this month' : `${formatPKR(r.budget.spent)} of ${formatPKR(r.budget.amount)}${level ? ` · ${level.label}` : ''}`} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <DailyBars days={r.daily} subtitle="Monday to Sunday" />
            <CategoryDonut items={r.by_category} subtitle={r.label} />
          </div>
          <section className="card" aria-labelledby="weekly-summary">
            <h2 id="weekly-summary" className="font-display text-lg font-bold text-ink">Weekly summary</h2>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-body">
              <li>You spent <b className="text-ink">{formatPKR(r.total_expenses)}</b> in {r.transactions} transaction(s); the previous week it was {formatPKR(r.previous_week.total_expenses)}.</li>
              {r.top_category && <li>Most of it went to <b className="text-ink">{r.top_category}</b>.</li>}
              {r.budget.alerts > 0 && <li>{r.budget.alerts} budget alert(s) are active this month (see Budgets).</li>}
              {r.goals.length > 0
                ? r.goals.map((g) => <li key={g.name}>Goal <b className="text-ink">{g.name}</b>: {g.percent == null ? g.state.replace('_', ' ') : `${Math.round(g.percent)}% done`}.</li>)
                : <li>No active savings goals.</li>}
            </ul>
            <p className="mt-3 text-xs text-mute">All figures are calculated from your recorded transactions; nothing is estimated by the AI.</p>
          </section>
        </div>
      )}
    </>
  )
}

function Monthly() {
  const [month, setMonth] = useState(currentMonth())
  const { loading, data: r, error } = useReport(getMonthlyReport, month)
  const isCurrent = month === currentMonth()
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <Stepper label={formatMonth(month)} onPrev={() => setMonth(addMonths(month, -1))} onNext={() => setMonth(addMonths(month, 1))}
          nextDisabled={loading || isCurrent} />
        {!isCurrent && <button type="button" className="text-sm font-semibold text-body underline" onClick={() => setMonth(currentMonth())}>This month</button>}
      </div>
      {loading && <Spinner label="Calculating your monthly report…" />}
      {error && <p className="card text-sm text-negative-deep" role="alert">{error}</p>}
      {r && !loading && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Tile label="Spent" value={formatPKR(r.total_expenses)} note={change(r.previous_month.change_percent, 'month')} />
            <Tile label="Income recorded" value={formatPKR(r.total_income)} note={`${r.transactions} transaction(s)`} />
            <Tile label="Top category" value={r.top_category ?? '—'}
              note={r.by_category[0] ? `${formatPKR(r.by_category[0].total)} · ${r.by_category[0].share}%` : 'No spending this month'} />
            <Tile label="Budget used" value={r.budget.utilization == null ? 'Not set' : `${r.budget.utilization}%`}
              note={r.budget.amount == null ? 'No budget for this month' : `${formatPKR(r.budget.spent)} of ${formatPKR(r.budget.amount)}`} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <CategoryDonut items={r.by_category} subtitle={r.label} />
            <BudgetComparison items={r.budget_comparison} subtitle={r.label} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <DailyBars days={r.daily} subtitle={r.label} />
            <TrendLine months={r.trend} subtitle={`6 months to ${r.label}`} />
          </div>
        </div>
      )}
    </>
  )
}

export default function Reports() {
  const [tab, setTab] = useState('weekly')
  return (
    <>
      <PageHeader eyebrow="Analytics" title="Reports"
        description="Weekly and monthly reports calculated from your actual records. Switch any chart to a table for exact numbers." />
      <div className="mb-6 inline-flex rounded-full p-1 neu-inset-sm" role="tablist" aria-label="Report period">
        {[['weekly', 'Weekly'], ['monthly', 'Monthly']].map(([value, label]) => (
          <button key={value} type="button" role="tab" aria-selected={tab === value} onClick={() => setTab(value)}
            className={`rounded-full px-5 py-2 text-sm font-semibold ${tab === value ? 'bg-brand text-on-brand neu-sm' : 'text-body hover:text-ink'}`}>
            {label}
          </button>
        ))}
      </div>
      {tab === 'weekly' ? <Weekly /> : <Monthly />}
    </>
  )
}
