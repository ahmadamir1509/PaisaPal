import Icon from '../Icon.jsx'
import { LEVEL_STYLES } from '../../utils/constants.js'

/** List of budget alerts from GET /api/budgets/summary (already sorted by severity). */
export default function BudgetAlerts({ alerts, title = 'Budget alerts' }) {
  if (!alerts?.length) return null
  return (
    <section className="card" aria-labelledby="alerts-title">
      <div className="flex items-center gap-2">
        <Icon name="alert" className="h-5 w-5 text-warning-deep" />
        <h2 id="alerts-title" className="text-lg font-semibold text-ink">
          {title}
        </h2>
        <span className="badge bg-sage text-ink">{alerts.length}</span>
      </div>
      <ul className="mt-4 space-y-2">
        {alerts.map((a) => {
          const style = LEVEL_STYLES[a.level]
          return (
            <li key={`${a.category}-${a.level}`} className={`flex items-start gap-3 rounded-2xl px-4 py-3 text-sm ${style.badge}`}>
              <span className="mt-0.5 shrink-0 font-semibold">
                {a.threshold ? `${a.threshold}%` : style.label}
              </span>
              <span className="text-ink">{a.message}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
