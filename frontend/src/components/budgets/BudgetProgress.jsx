import { LEVEL_STYLES } from '../../utils/constants.js'

/**
 * Progress bar for a budget. Width = utilization (capped at 100%).
 * Small ticks mark the alert thresholds below 100% (e.g. 75% and 90%).
 */
export default function BudgetProgress({ utilization, level, thresholds = [], size = 'md', label }) {
  const style = LEVEL_STYLES[level] ?? LEVEL_STYLES.ok
  // A zero budget with spending has no utilization number but is fully "used"
  const pct = utilization == null ? (level === 'exceeded' ? 100 : 0) : Math.min(utilization, 100)
  const height = size === 'lg' ? 'h-3' : 'h-2'

  return (
    <div
      className={`relative ${height} w-full overflow-hidden rounded-full neu-inset-sm`}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pct)}
      aria-label={label}
    >
      <div className={`h-full rounded-full ${style.bar} transition-[width] duration-500`} style={{ width: `${pct}%` }} />
      {thresholds
        .filter((t) => t < 100)
        .map((t) => (
          <span key={t} className="absolute inset-y-0 w-0.5 bg-ink/35" style={{ left: `${t}%` }} aria-hidden="true" />
        ))}
    </div>
  )
}

export function LevelBadge({ level }) {
  const style = LEVEL_STYLES[level] ?? LEVEL_STYLES.ok
  return <span className={`badge ${style.badge}`}>{style.label}</span>
}
