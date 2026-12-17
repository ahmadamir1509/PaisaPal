import { formatPKR } from '../../utils/format.js'

/** Shared tooltip: label on top, one row per series with its colour swatch. Text stays in ink. */
export default function ChartTooltip({ active, payload, label, labelFormatter }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl bg-canvas px-3 py-2 text-xs shadow-lg ring-1 ring-sage-strong">
      {label !== undefined && <p className="mb-1 font-semibold text-ink">{labelFormatter ? labelFormatter(label, payload) : label}</p>}
      {payload.map((p) => (
        <p key={p.dataKey ?? p.name} className="flex items-center gap-2 text-ink">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: p.payload?.color || p.color || p.fill }} aria-hidden="true" />
          <span className="text-body">{p.name}</span>
          <span className="ml-auto pl-3 font-semibold tabular-nums">{formatPKR(p.value)}</span>
        </p>
      ))}
    </div>
  )
}
