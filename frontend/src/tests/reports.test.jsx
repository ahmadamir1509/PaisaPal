import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import CategoryDonut from '../components/charts/CategoryDonut.jsx'
import BudgetComparison from '../components/charts/BudgetComparison.jsx'
import Dashboard from '../pages/Dashboard.jsx'
import Reports from '../pages/Reports.jsx'
import { CATEGORICAL, OTHER, foldCategories, shortRs } from '../utils/chartColors.js'

const fake = vi.hoisted(() => ({ dashboard: null, weekly: null, monthly: null, calls: [] }))
vi.mock('../services/reportService.js', () => ({
  getDashboard: async () => fake.dashboard,
  getWeeklyReport: async (w) => (fake.calls.push(['weekly', w]), fake.weekly),
  getMonthlyReport: async (m) => (fake.calls.push(['monthly', m]), fake.monthly),
}))
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => ({ user: { full_name: 'Ayesha Khan' } }) }))
vi.mock('../components/BackendStatusCard.jsx', () => ({ default: () => null }))
vi.mock('../components/AiStatusCard.jsx', () => ({ default: () => null }))

const cat = (category, total, share, count = 1) => ({ category, total, share, count })
const trend = [{ month: '2026-12', label: 'Dec 2026', expenses: 4000, income: 85000, transactions: 3 }]

describe('chart helpers', () => {
  it('keeps colours in fixed order and folds the tail into Other', () => {
    const items = Array.from({ length: 10 }, (_, i) => cat(`C${i}`, 100 - i, 10))
    const folded = foldCategories(items)
    expect(folded).toHaveLength(8)
    expect(folded.slice(0, 7).map((c) => c.color)).toEqual(CATEGORICAL.slice(0, 7))
    expect(folded[7]).toMatchObject({ category: 'Other (3)', total: 93 + 92 + 91, color: OTHER })
  })
  it('shortens axis values the Pakistani way', () => {
    expect([shortRs(850), shortRs(1500), shortRs(250000)]).toEqual(['850', '1.5k', '2.5L'])
  })
})

describe('charts can be read as tables', () => {
  it('category donut legend and table show real amounts', () => {
    render(<CategoryDonut items={[cat('Groceries', 3000, 75, 2), cat('Transport', 1000, 25)]} />)
    const legend = screen.getByRole('list', { name: 'Legend' })
    expect(legend).toHaveTextContent('GroceriesRs. 3,00075%')
    fireEvent.click(screen.getByRole('button', { name: 'Table' }))
    expect(screen.getByRole('table')).toHaveTextContent('Transport')
  })
  it('budget comparison names over-budget categories in text, not only colour', () => {
    render(<BudgetComparison items={[{ category: 'Food', budget: 5000, spent: 6200, utilization: 124 }, { category: 'Rent', budget: 40000, spent: 40000, utilization: 100 }]} />)
    expect(screen.getByText('Over budget: Food (Rs. 1,200 over).')).toBeInTheDocument()
  })
  it('shows an honest empty state', () => {
    render(<CategoryDonut items={[]} />)
    expect(screen.getByText('No spending recorded for this period.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Table' })).not.toBeInTheDocument()
  })
})

describe('Dashboard', () => {
  beforeEach(() => {
    fake.dashboard = {
      month: '2026-12', month_label: 'December 2026', monthly_income: 85000, income_recorded: 0, total_expenses: 4000, transactions: 2,
      budget: { source: 'overall', amount: 20000, remaining: 16000, utilization: 20, level: 'ok', daily_allowance: 1066.67, days_left: 15 },
      alerts: [], by_category: [cat('Groceries', 3000, 75)], trend,
      recent: [{ id: 1, amount: 3000, category: 'Groceries', description: 'vegetables', transaction_date: '2026-12-17', transaction_type: 'expense' }],
      goals: [{ id: 1, name: 'Laptop', goal_type: 'savings_target', progress: { state: 'in_progress', percent: 10, current: 5000, target: 50000 } }],
      goals_total: 1, due_recurring: 0,
    }
  })
  it('shows real figures from the backend', async () => {
    render(<MemoryRouter><Dashboard /></MemoryRouter>)
    expect(await screen.findByText('Rs. 85,000')).toBeInTheDocument()
    expect(screen.getByText('Rs. 16,000')).toBeInTheDocument()
    expect(screen.getByText(/left of Rs. 20,000 · 20% used/)).toBeInTheDocument()
    expect(screen.getByText('vegetables')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Laptop progress' })).toHaveAttribute('aria-valuenow', '10')
  })
  it('says when income and budget are not set (no made-up numbers)', async () => {
    fake.dashboard = { ...fake.dashboard, monthly_income: null, budget: { source: 'none' }, recent: [], goals: [], goals_total: 0 }
    render(<MemoryRouter><Dashboard /></MemoryRouter>)
    expect(await screen.findByText('Add it on the Memory page')).toBeInTheDocument()
    expect(screen.getByText('Set a monthly budget')).toBeInTheDocument()
    expect(screen.getByText(/Nothing recorded yet/)).toBeInTheDocument()
  })
})

describe('Reports page', () => {
  beforeEach(() => {
    fake.calls = []
    fake.weekly = {
      week_start: '2026-12-14', week_end: '2026-12-20', label: '14 Dec – 20 Dec 2026', total_expenses: 4000, total_income: 0, transactions: 2,
      by_category: [cat('Groceries', 3000, 75)], top_category: 'Groceries',
      daily: [{ date: '2026-12-14', label: 'Mon', total: 4000, future: false }],
      previous_week: { week_start: '2026-12-07', total_expenses: 2000, change_percent: 100 },
      budget: { month: '2026-12', source: 'none', amount: null, spent: 4000, utilization: null, level: null, alerts: 0 }, goals: [],
    }
    fake.monthly = {
      month: '2026-12', label: 'December 2026', total_expenses: 4000, total_income: 85000, transactions: 3,
      by_category: [cat('Groceries', 3000, 75)], top_category: 'Groceries', daily: [], trend,
      previous_month: { month: '2026-11', total_expenses: 0, change_percent: null },
      budget: { amount: null, utilization: null }, budget_comparison: [], alerts: [], goals: [],
    }
  })
  it('weekly tab shows the week and the change vs last week', async () => {
    render(<Reports />)
    expect((await screen.findAllByText('14 Dec – 20 Dec 2026')).length).toBeGreaterThan(0)
    expect(screen.getByText('▲ 100% vs the previous week')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Weekly summary' })).toHaveTextContent('Most of it went to Groceries')
  })
  it('monthly tab loads the monthly report', async () => {
    render(<Reports />)
    fireEvent.click(screen.getByRole('tab', { name: 'Monthly' }))
    expect(await screen.findByText('Rs. 85,000')).toBeInTheDocument()
    expect(screen.getByText('No spending the previous month to compare with')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Budget vs spent' })).getByText(/No category budgets/)).toBeInTheDocument()
    expect(fake.calls.some(([k]) => k === 'monthly')).toBe(true)
  })
})
