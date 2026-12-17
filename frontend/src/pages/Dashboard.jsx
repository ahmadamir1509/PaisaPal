import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Spinner from '../components/Spinner.jsx'
import BackendStatusCard from '../components/BackendStatusCard.jsx'
import AiStatusCard from '../components/AiStatusCard.jsx'
import BudgetAlerts from '../components/budgets/BudgetAlerts.jsx'
import CategoryDonut from '../components/charts/CategoryDonut.jsx'
import TrendLine from '../components/charts/TrendLine.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { getDashboard } from '../services/reportService.js'
import { getErrorMessage } from '../services/api.js'
import { GOAL_STATE_STYLES, LEVEL_STYLES } from '../utils/constants.js'
import { formatDate, formatPKR } from '../utils/format.js'

function Stat({ label, value, note, to, tone = 'text-ink' }) {
  const body = (
    <>
      <p className="eyebrow">{label}</p>
      <p className={`mt-2 font-display text-2xl font-extrabold tabular-nums sm:text-3xl ${tone}`}>{value}</p>
      {note && <p className="mt-1 text-sm text-body">{note}</p>}
    </>
  )
  return to ? (
    <Link to={to} className="card block transition-shadow duration-200 hover:neu-sm active:neu-inset">{body}</Link>
  ) : (
    <div className="card">{body}</div>
  )
}

function budgetStat(b) {
  if (!b || b.source === 'none' || b.amount == null) return { value: 'Not set', note: 'Set a monthly budget' }
  const over = b.remaining < 0
  const level = LEVEL_STYLES[b.level]
  return {
    value: over ? `−${formatPKR(-b.remaining)}` : formatPKR(b.remaining),
    note: `${over ? 'over' : 'left'} of ${formatPKR(b.amount)} · ${b.utilization}% used${b.daily_allowance != null && !over ? ` · ${formatPKR(b.daily_allowance)}/day` : ''}`,
    tone: level?.text ?? 'text-ink',
  }
}

function GoalsCard({ goals, total }) {
  return (
    <section className="card" aria-labelledby="goals-title">
      <div className="flex items-center justify-between">
        <h2 id="goals-title" className="font-display text-lg font-bold text-ink">Savings goals</h2>
        <Link to="/goals" className="text-sm font-semibold text-body hover:text-ink">All goals →</Link>
      </div>
      {goals.length === 0 ? (
        <p className="mt-4 text-sm text-body">No active goals. <Link to="/goals" className="font-semibold underline">Create one</Link>, or tell the assistant “Save Rs. 50,000 for a laptop”.</p>
      ) : (
        <ul className="mt-4 space-y-4">
          {goals.map((g) => {
            const p = g.progress
            const style = GOAL_STATE_STYLES[p.state] ?? GOAL_STATE_STYLES.in_progress
            const pct = Math.max(0, Math.min(p.percent ?? 0, 100))
            return (
              <li key={g.id}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="truncate font-semibold text-ink">{g.name}</span>
                  <span className="shrink-0 tabular-nums text-body">
                    {p.percent == null ? style.label : `${Math.round(p.percent)}%`}
                  </span>
                </div>
                <div className="mt-1.5 h-2 overflow-hidden rounded-full neu-inset-sm" role="progressbar" aria-valuemin={0} aria-valuemax={100}
                  aria-valuenow={Math.round(pct)} aria-label={`${g.name} progress`}>
                  <div className={`h-full rounded-full ${style.bar}`} style={{ width: `${pct}%` }} />
                </div>
                {p.target != null && g.goal_type !== 'spending_reduction' && (
                  <p className="mt-1 text-xs text-mute tabular-nums">{formatPKR(p.current)} of {formatPKR(p.target)}</p>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {total > goals.length && <p className="mt-3 text-xs text-mute">+{total - goals.length} more</p>}
    </section>
  )
}

function RecentCard({ items }) {
  return (
    <section className="card" aria-labelledby="recent-title">
      <div className="flex items-center justify-between">
        <h2 id="recent-title" className="font-display text-lg font-bold text-ink">Recent transactions</h2>
        <Link to="/expenses" className="text-sm font-semibold text-body hover:text-ink">All →</Link>
      </div>
      {items.length === 0 ? (
        <p className="mt-4 text-sm text-body">Nothing recorded yet. Try the assistant: “I spent Rs. 850 on groceries today.”</p>
      ) : (
        <ul className="mt-3 divide-y divide-sage">
          {items.map((e) => (
            <li key={e.id} className="flex items-center gap-3 py-2.5 text-sm">
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-ink">{e.description || e.category}</p>
                <p className="text-xs text-mute">{e.category} · {formatDate(e.transaction_date)}</p>
              </div>
              <span className={`shrink-0 font-semibold tabular-nums ${e.transaction_type === 'income' ? 'text-positive-deep' : 'text-ink'}`}>
                {e.transaction_type === 'income' ? '+' : ''}{formatPKR(e.amount)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const firstName = user?.full_name?.split(' ')[0]
  const [state, setState] = useState({ loading: true, data: null, error: '' })

  useEffect(() => {
    let active = true
    getDashboard()
      .then((data) => active && setState({ loading: false, data, error: '' }))
      .catch((err) => active && setState({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [])

  const d = state.data
  const budget = budgetStat(d?.budget)

  return (
    <>
      <PageHeader
        eyebrow={d ? d.month_label : 'Dashboard'}
        title={firstName ? `Welcome, ${firstName}` : 'Welcome to PaisaPal'}
        description="Your month at a glance. Every number below is calculated from your own records."
        actions={
          <Link to="/assistant" className="btn-primary">
            <Icon name="chat" className="h-5 w-5" /> Ask the assistant
          </Link>
        }
      />

      {state.loading && <Spinner label="Loading your dashboard…" />}
      {state.error && (
        <p className="card text-sm text-negative-deep" role="alert">Could not load your dashboard: {state.error}</p>
      )}

      {d && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Monthly income" to="/memory"
              value={d.monthly_income != null ? formatPKR(d.monthly_income) : 'Not set'}
              note={d.monthly_income != null ? 'From your memory profile' : 'Add it on the Memory page'} />
            <Stat label="Spent this month" to="/expenses" value={formatPKR(d.total_expenses)}
              note={`${d.transactions} transaction(s)${d.income_recorded ? ` · ${formatPKR(d.income_recorded)} income recorded` : ''}`} />
            <Stat label="Remaining budget" to="/budgets" value={budget.value} note={budget.note} tone={budget.tone} />
            <Stat label="Recurring due" to="/recurring" value={String(d.due_recurring)}
              note={d.due_recurring ? 'Waiting for you to record or skip' : 'Nothing due right now'} />
          </div>

          <BudgetAlerts alerts={d.alerts} />

          <div className="grid gap-6 lg:grid-cols-2">
            <CategoryDonut items={d.by_category} subtitle={d.month_label} />
            <TrendLine months={d.trend} />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <RecentCard items={d.recent} />
            <GoalsCard goals={d.goals} total={d.goals_total} />
          </div>
        </div>
      )}

      <details className="mt-6 card">
        <summary className="cursor-pointer text-sm font-semibold text-ink">System status</summary>
        <div className="mt-4 grid gap-6 lg:grid-cols-2">
          <BackendStatusCard />
          <AiStatusCard />
        </div>
      </details>
    </>
  )
}
