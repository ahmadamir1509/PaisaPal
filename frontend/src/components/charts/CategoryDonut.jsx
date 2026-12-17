import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import ChartCard from './ChartCard.jsx'
import ChartTooltip from './ChartTooltip.jsx'
import { foldCategories, SURFACE } from '../../utils/chartColors.js'
import { formatPKR } from '../../utils/format.js'

const COLUMNS = [
  { key: 'category', label: 'Category' },
  { key: 'total', label: 'Spent', right: true, format: formatPKR },
  { key: 'share', label: 'Share', right: true, format: (v) => `${v}%` },
  { key: 'count', label: 'Transactions', right: true },
]

/** Category-wise spending (part of a whole). Legend lists every slice with its amount, so colour is never the only cue. */
export default function CategoryDonut({ items, title = 'Spending by category', subtitle }) {
  const data = foldCategories(items || [])
  const total = data.reduce((s, c) => s + c.total, 0)
  return (
    <ChartCard title={title} subtitle={subtitle} columns={COLUMNS} rows={data} empty={!data.length} emptyText="No spending recorded for this period.">
      <div className="flex flex-col items-center gap-6 sm:flex-row">
        <div className="relative h-52 w-52 shrink-0">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={data} dataKey="total" nameKey="category" innerRadius="62%" outerRadius="100%" paddingAngle={0}
                stroke={SURFACE} strokeWidth={2} isAnimationActive={false}>
                {data.map((c) => <Cell key={c.category} fill={c.color} />)}
              </Pie>
              <Tooltip content={<ChartTooltip />} />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-xs text-mute">Total</span>
            <span className="font-display text-lg font-bold tabular-nums text-ink">{formatPKR(total)}</span>
          </div>
        </div>
        <ul className="w-full space-y-1.5 text-sm" aria-label="Legend">
          {data.map((c) => (
            <li key={c.category} className="flex items-center gap-2">
              <span className="h-3 w-3 shrink-0 rounded-sm" style={{ background: c.color }} aria-hidden="true" />
              <span className="truncate text-ink">{c.category}</span>
              <span className="ml-auto tabular-nums text-ink">{formatPKR(c.total)}</span>
              <span className="w-12 text-right tabular-nums text-mute">{c.share}%</span>
            </li>
          ))}
        </ul>
      </div>
    </ChartCard>
  )
}
