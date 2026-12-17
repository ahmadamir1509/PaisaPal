import Icon from '../Icon.jsx'
import { GOAL_STATE_STYLES, GOAL_TYPES } from '../../utils/constants.js'
import { formatDate, formatPKR } from '../../utils/format.js'

function Bar({ percent, barClass, label }) {
  const pct = Math.max(0, Math.min(percent ?? 0, 100))
  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full neu-inset-sm" role="progressbar" aria-valuemin={0}
      aria-valuemax={100} aria-valuenow={Math.round(pct)} aria-label={label}>
      <div className={`h-full rounded-full ${barClass} transition-[width] duration-500`} style={{ width: `${pct}%` }} />
    </div>
  )
}

function Figures({ goal }) {
  const p = goal.progress
  if (goal.goal_type === 'spending_reduction') {
    if (p.state === 'no_baseline') return <p className="text-sm text-body">Spent this month: {formatPKR(p.current)}</p>
    return (
      <dl className="grid grid-cols-3 gap-3 text-sm">
        <div><dt className="text-xs text-mute">Last month</dt><dd className="font-semibold tabular-nums">{formatPKR(p.baseline)}</dd></div>
        <div><dt className="text-xs text-mute">Limit now</dt><dd className="font-semibold tabular-nums">{formatPKR(p.target)}</dd></div>
        <div><dt className="text-xs text-mute">Spent</dt><dd className="font-semibold tabular-nums">{formatPKR(p.current)}</dd></div>
      </dl>
    )
  }
  return (
    <p className="text-sm text-body tabular-nums">
      <span className="font-semibold text-ink">{formatPKR(p.current)}</span> of {formatPKR(p.target)}
      {goal.goal_type === 'monthly_savings' && <span className="text-mute"> · {p.period_label}</span>}
    </p>
  )
}

export default function GoalCard({ goal, onContribute, onEdit, onDelete }) {
  const p = goal.progress
  const style = GOAL_STATE_STYLES[p.state]
  const type = GOAL_TYPES.find((t) => t.value === goal.goal_type)
  const inactive = goal.status !== 'active'
  const headline =
    goal.goal_type === 'spending_reduction'
      ? `−${goal.target_percent}% ${goal.category}`
      : p.percent == null ? '—' : `${Math.round(p.percent)}%`

  return (
    <article className={`card flex flex-col ${inactive ? 'opacity-75' : ''}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="eyebrow">{type?.label}</p>
          <h3 className="mt-1 truncate text-lg font-semibold text-ink" title={goal.name}>{goal.name}</h3>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" className="btn-ghost" onClick={() => onEdit(goal)} aria-label={`Edit goal ${goal.name}`}>
            <Icon name="pencil" className="h-4 w-4" />
          </button>
          <button type="button" className="btn-ghost hover:bg-negative-pale hover:text-negative-deep" onClick={() => onDelete(goal)}
            aria-label={`Delete goal ${goal.name}`}>
            <Icon name="trash" className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="mt-4 flex items-end justify-between gap-3">
        <p className="font-display text-3xl font-extrabold tracking-tight text-ink">{headline}</p>
        <span className={`badge ${inactive ? 'bg-sage text-body' : style.badge}`}>
          {inactive ? goal.status[0].toUpperCase() + goal.status.slice(1) : style.label}
        </span>
      </div>

      <div className="mt-3">
        <Bar percent={p.percent} barClass={style.bar} label={`${goal.name} progress`} />
      </div>
      <div className="mt-3"><Figures goal={goal} /></div>

      <p className="mt-3 flex-1 text-sm text-body">{p.explanation}</p>
      {goal.target_date && (
        <p className="mt-2 text-xs text-mute">Target date: {formatDate(goal.target_date)}</p>
      )}

      {goal.goal_type === 'savings_target' && !inactive && (
        <button type="button" className="btn-primary mt-5 w-full py-2.5" onClick={() => onContribute(goal)}>
          <Icon name="plus" className="h-4 w-4" /> Add money saved
        </button>
      )}
    </article>
  )
}
