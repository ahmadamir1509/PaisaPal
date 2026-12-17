import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import BudgetProgress from '../components/budgets/BudgetProgress.jsx'
import { addMonths, currentMonth, formatMonth } from '../utils/format.js'
import { parseThresholds, validateBudget } from '../utils/validation.js'

describe('month helpers', () => {
  it('moves across year boundaries', () => {
    expect(addMonths('2026-12', 1)).toBe('2027-01')
    expect(addMonths('2026-01', -1)).toBe('2025-12')
    expect(formatMonth('2026-12')).toBe('December 2026')
    expect(currentMonth(new Date(2026, 11, 31, 23, 59))).toBe('2026-12')
  })
})

describe('parseThresholds', () => {
  it('parses, sorts and de-duplicates', () => {
    expect(parseThresholds('100, 75 90,75')).toEqual([75, 90, 100])
  })
  it.each(['', 'abc', '0', '201', '10.5', '1,2,3,4,5,6'])('rejects %s', (text) => {
    expect(parseThresholds(text)).toBeNull()
  })
})

describe('validateBudget', () => {
  const ok = { category: 'Groceries', amount: '10000', thresholds: '75, 90, 100' }
  it('accepts a valid budget, including zero', () => {
    expect(validateBudget(ok)).toEqual({})
    expect(validateBudget({ ...ok, amount: '0' })).toEqual({})
  })
  it('rejects negative amounts and bad thresholds', () => {
    expect(validateBudget({ ...ok, amount: '-1' })).toHaveProperty('amount')
    expect(validateBudget({ ...ok, thresholds: 'x' })).toHaveProperty('thresholds')
    expect(validateBudget({ ...ok, category: '' })).toHaveProperty('category')
  })
})

describe('BudgetProgress', () => {
  it('caps the bar at 100% and reports progress for screen readers', () => {
    render(<BudgetProgress utilization={125} level="exceeded" thresholds={[75, 90, 100]} label="Food" />)
    const bar = screen.getByRole('progressbar', { name: 'Food' })
    expect(bar).toHaveAttribute('aria-valuenow', '100')
    expect(bar.firstChild).toHaveStyle({ width: '100%' })
  })
  it('shows a zero budget with spending as full', () => {
    render(<BudgetProgress utilization={null} level="exceeded" label="Zero" />)
    expect(screen.getByRole('progressbar', { name: 'Zero' })).toHaveAttribute('aria-valuenow', '100')
  })
})
