import Icon from '../Icon.jsx'
import BudgetProgress, { LevelBadge } from './BudgetProgress.jsx'
import { formatPKR } from '../../utils/format.js'
import { LEVEL_STYLES } from '../../utils/constants.js'

function Figure({ label, value, tone = 'text-ink' }) {
  return (
    <div>
      <p className="eyebrow">{label}</p>
      <p className={`mt-1 text-xl font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  )
}

/** The month at a glance: total spent vs the overall budget (all numbers come from the backend). */
export default function OverallBudgetCard({ summary, onSetOverall, onEdit, onDelete }) {
  const o = summary.overall
  const hasBudget = o.source !== 'none'
  const over = hasBudget && o.remaining < 0
  const style = LEVEL_STYLES[o.level]

  return (
    <section className="card" aria-labelledby="overall-title">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="eyebrow">{summary.month_label}</p>
          <h2 id="overall-title" className="mt-1 text-xl font-semibold text-ink">
            Monthly budget
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {hasBudget && <LevelBadge level={o.level} />}
          {o.source === 'overall' && (
            <>
              <button type="button" className="btn-ghost" onClick={onEdit} aria-label="Edit overall budget">
                <Icon name="pencil" className="h-4 w-4" />
              </button>
              <button
                type="button"
                className="btn-ghost hover:bg-negative-pale hover:text-negative-deep"
                onClick={onDelete}
                aria-label="Delete overall budget"
              >
                <Icon name="trash" className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>

      <p className="mt-5 font-display text-4xl font-extrabold tracking-tight text-ink tabular-nums sm:text-5xl">
        {formatPKR(o.spent)}
        {hasBudget && <span className="text-2xl font-bold text-mute sm:text-3xl"> / {formatPKR(o.amount)}</span>}
      </p>
      <p className="mt-1 text-sm text-body">
        spent across {summary.transactions} transaction{summary.transactions === 1 ? '' : 's'}
        {o.source === 'sum_of_categories' && ' · total of your category budgets'}
      </p>

      {hasBudget ? (
        <>
          <div className="mt-5">
            <BudgetProgress utilization={o.utilization} level={o.level} thresholds={o.alert_thresholds} size="lg" label="Overall budget used" />
          </div>
          <div className="mt-6 grid grid-cols-2 gap-6 sm:grid-cols-3">
            <Figure
              label={over ? 'Over by' : 'Remaining'}
              value={formatPKR(Math.abs(o.remaining))}
              tone={over ? 'text-negative-deep' : 'text-ink'}
            />
            <Figure label="Used" value={o.utilization == null ? '—' : `${o.utilization}%`} tone={style.text} />
            {o.daily_allowance != null && (
              <Figure label={`Per day · ${o.days_left} days left`} value={formatPKR(o.daily_allowance)} />
            )}
          </div>
          {o.source === 'sum_of_categories' && (
            <button type="button" className="btn-secondary mt-6" onClick={onSetOverall}>
              Set an overall budget
            </button>
          )}
        </>
      ) : (
        <div className="mt-6 flex flex-col gap-4 rounded-2xl neu-inset-sm p-5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-body">No budget for this month yet. Set an overall limit to see what is left.</p>
          <button type="button" className="btn-primary shrink-0" onClick={onSetOverall}>
            <Icon name="plus" className="h-5 w-5" /> Set monthly budget
          </button>
        </div>
      )}
    </section>
  )
}
