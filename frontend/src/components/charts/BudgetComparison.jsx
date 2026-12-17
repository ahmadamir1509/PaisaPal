import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartCard from './ChartCard.jsx'
import ChartTooltip from './ChartTooltip.jsx'
import { AXIS, BUDGET, EXPENSE, GRID, LABEL, OVER, shortRs } from '../../utils/chartColors.js'
import { formatPKR } from '../../utils/format.js'

const COLUMNS = [
  { key: 'category', label: 'Category' },
  { key: 'budget', label: 'Budget', right: true, format: formatPKR },
  { key: 'spent', label: 'Spent', right: true, format: formatPKR },
  { key: 'utilization', label: 'Used', right: true, format: (v) => (v == null ? '–' : `${v}%`) },
]

/** Budget vs actual per category. Over-budget bars turn red AND are named in the note below (not colour alone). */
export default function BudgetComparison({ items, subtitle }) {
  const data = items || []
  const over = data.filter((c) => c.spent > c.budget)
  return (
    <ChartCard title="Budget vs spent" subtitle={subtitle} columns={COLUMNS} rows={data} empty={!data.length}
      emptyText="No category budgets for this month. Set them on the Budgets page.">
      <div style={{ height: Math.max(160, data.length * 44 + 40) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }} barGap={2} barCategoryGap="24%">
            <CartesianGrid horizontal={false} stroke={GRID} />
            <XAxis type="number" tickFormatter={shortRs} tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 12 }} />
            <YAxis type="category" dataKey="category" tickLine={false} axisLine={false} tick={{ fill: LABEL, fontSize: 12 }} width={96} />
            <Tooltip content={<ChartTooltip />} cursor={{ fill: GRID }} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="budget" name="Budget" fill={BUDGET} radius={[0, 4, 4, 0]} maxBarSize={14} isAnimationActive={false} />
            <Bar dataKey="spent" name="Spent" fill={EXPENSE} radius={[0, 4, 4, 0]} maxBarSize={14} isAnimationActive={false}>
              {data.map((c) => <Cell key={c.category} fill={c.spent > c.budget ? OVER : EXPENSE} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {over.length > 0 && (
        <p className="mt-3 text-sm text-negative-deep">
          Over budget: {over.map((c) => `${c.category} (${formatPKR(c.spent - c.budget)} over)`).join(', ')}.
        </p>
      )}
    </ChartCard>
  )
}
