import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import GoalCard from '../components/goals/GoalCard.jsx'
import { validateGoal, validateRecurring } from '../utils/validation.js'

describe('validateGoal', () => {
  const base = { name: 'Laptop', goal_type: 'savings_target', target_amount: '150000', current_amount: '', target_date: '', isNew: true }

  it('accepts a valid savings target', () => {
    expect(validateGoal(base, '2026-12-17')).toEqual({})
  })
  it('requires a name and a positive amount', () => {
    const e = validateGoal({ ...base, name: '  ', target_amount: '0' }, '2026-12-17')
    expect(e.name).toBeTruthy()
    expect(e.target_amount).toBeTruthy()
  })
  it('rejects a past target date only for new goals', () => {
    expect(validateGoal({ ...base, target_date: '2026-01-01' }, '2026-12-17').target_date).toBeTruthy()
    expect(validateGoal({ ...base, target_date: '2026-01-01', isNew: false }, '2026-12-17')).toEqual({})
  })
  it('needs a category and 1-100 percent for spending reduction', () => {
    const r = { ...base, goal_type: 'spending_reduction', target_amount: '', category: '', target_percent: '150' }
    const e = validateGoal(r, '2026-12-17')
    expect(e.category).toBeTruthy()
    expect(e.target_percent).toBeTruthy()
    expect(validateGoal({ ...r, category: 'Food', target_percent: '20' }, '2026-12-17')).toEqual({})
  })
})

describe('validateRecurring', () => {
  const ok = { name: 'Rent', amount: '40000', category: 'Rent', frequency: 'monthly', start_date: '2026-12-01', next_due_date: '' }
  it('accepts a valid item', () => {
    expect(validateRecurring(ok)).toEqual({})
  })
  it('rejects bad values', () => {
    const e = validateRecurring({ ...ok, amount: '-5', category: 'Pets', frequency: 'hourly' })
    expect(Object.keys(e).sort()).toEqual(['amount', 'category', 'frequency'])
  })
  it('does not allow a next due date before the start date', () => {
    expect(validateRecurring({ ...ok, next_due_date: '2026-11-30' }).next_due_date).toBeTruthy()
  })
})

describe('GoalCard', () => {
  it('shows backend-calculated progress, not its own maths', () => {
    const goal = {
      id: 1, name: 'Laptop', goal_type: 'savings_target', status: 'active', category: null,
      target_amount: 150000, current_amount: 30000, target_percent: null, target_date: null,
      progress: { percent: 20, state: 'in_progress', current: 30000, target: 150000, remaining: 120000, monthly_needed: null, explanation: 'Rs. 1,20,000 to go.' },
    }
    render(<MemoryRouter><GoalCard goal={goal} onEdit={vi.fn()} onContribute={vi.fn()} onDelete={vi.fn()} /></MemoryRouter>)
    expect(screen.getByText('Laptop')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: /Laptop progress/ })).toHaveAttribute('aria-valuenow', '20')
    expect(screen.getByText('Rs. 1,20,000 to go.')).toBeInTheDocument()
  })
})
