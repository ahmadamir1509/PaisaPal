import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartCard from './ChartCard.jsx'
import ChartTooltip from './ChartTooltip.jsx'
import { AXIS, EXPENSE, GRID, shortRs } from '../../utils/chartColors.js'
import { formatDate, formatPKR } from '../../utils/format.js'

const COLUMNS = [
  { key: 'date', label: 'Date', format: (v) => formatDate(v) },
  { key: 'total', label: 'Spent', right: true, format: formatPKR },
]

/** Daily spending (one series, magnitude over days). Days still in the future are not drawn. */
export default function DailyBars({ days, title = 'Daily spending', subtitle }) {
  const data = (days || []).filter((d) => !d.future)
  const empty = !data.some((d) => d.total > 0)
  return (
    <ChartCard title={title} subtitle={subtitle} columns={COLUMNS} rows={data} empty={empty} emptyText="No spending on any day of this period.">
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={days} margin={{ top: 4, right: 4, bottom: 0, left: 0 }} barCategoryGap="20%">
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 12 }} interval="preserveStartEnd" minTickGap={8} />
            <YAxis tickFormatter={shortRs} tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 12 }} width={44} />
            <Tooltip content={<ChartTooltip labelFormatter={(_, p) => formatDate(p?.[0]?.payload?.date)} />} cursor={{ fill: GRID }} />
            <Bar dataKey="total" name="Spent" fill={EXPENSE} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}
