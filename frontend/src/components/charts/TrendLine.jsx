import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartCard from './ChartCard.jsx'
import ChartTooltip from './ChartTooltip.jsx'
import { AXIS, EXPENSE, GRID, INCOME, LABEL, shortRs, SURFACE } from '../../utils/chartColors.js'
import { formatPKR } from '../../utils/format.js'

const COLUMNS = [
  { key: 'label', label: 'Month' },
  { key: 'expenses', label: 'Expenses', right: true, format: formatPKR },
  { key: 'income', label: 'Income recorded', right: true, format: formatPKR },
  { key: 'transactions', label: 'Transactions', right: true },
]

/** Monthly expenses (and recorded income) over the last 6 months, on ONE axis. */
export default function TrendLine({ months, title = 'Monthly trend', subtitle = 'Last 6 months' }) {
  const data = months || []
  const empty = !data.some((m) => m.expenses > 0 || m.income > 0)
  const showIncome = data.some((m) => m.income > 0)
  return (
    <ChartCard title={title} subtitle={subtitle} columns={COLUMNS} rows={data} empty={empty} emptyText="No transactions in the last 6 months.">
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 12 }} tickFormatter={(l) => l.split(' ')[0]} />
            <YAxis tickFormatter={shortRs} tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 12 }} width={44} />
            <Tooltip content={<ChartTooltip />} cursor={{ stroke: AXIS, strokeDasharray: '3 3' }} />
            {showIncome && <Legend iconType="plainline" wrapperStyle={{ fontSize: 12, color: LABEL }} />}
            <Line type="monotone" dataKey="expenses" name="Expenses" stroke={EXPENSE} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, fill: SURFACE }}
              activeDot={{ r: 5 }} isAnimationActive={false} />
            {showIncome && (
              <Line type="monotone" dataKey="income" name="Income" stroke={INCOME} strokeWidth={2} strokeDasharray="6 3"
                dot={{ r: 4, strokeWidth: 2, fill: SURFACE }} activeDot={{ r: 5 }} isAnimationActive={false} />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}
