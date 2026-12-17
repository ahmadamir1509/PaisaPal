import { describe, expect, it } from 'vitest'
import { formatPKR, formatDate, todayISO } from '../utils/format.js'
import { validateExpense, validateRegistration } from '../utils/validation.js'

describe('formatPKR', () => {
  it('formats whole and fractional rupees', () => {
    expect(formatPKR(12000)).toBe('Rs. 12,000')
    expect(formatPKR(850.5)).toBe('Rs. 850.50')
    expect(formatPKR(0)).toBe('Rs. 0')
  })
})

describe('dates', () => {
  it('uses the local calendar date, not UTC', () => {
    expect(todayISO(new Date(2026, 11, 17, 2, 30))).toBe('2026-12-17')
  })
  it('formats ISO dates for display', () => {
    expect(formatDate('2026-12-17')).toBe('17 Dec 2026')
  })
})

describe('validateExpense', () => {
  const valid = { amount: '850', category: 'Groceries', description: '', transaction_date: '2026-12-17' }
  const today = '2026-12-17'

  it('accepts a valid expense', () => {
    expect(validateExpense(valid, today)).toEqual({})
  })
  it.each([
    [{ amount: '' }, 'amount'],
    [{ amount: '-500' }, 'amount'],
    [{ amount: '0' }, 'amount'],
    [{ amount: '10.555' }, 'amount'],
    [{ category: '' }, 'category'],
    [{ category: 'Crypto' }, 'category'],
    [{ transaction_date: '2026-12-18' }, 'transaction_date'],
    [{ description: 'x'.repeat(501) }, 'description'],
  ])('rejects %o', (change, field) => {
    expect(validateExpense({ ...valid, ...change }, today)).toHaveProperty(field)
  })
})

describe('validateRegistration', () => {
  it('requires a letter, a number and a special character in the password', () => {
    const base = { fullName: 'Ali', email: 'ali@example.com', confirm: '' }
    expect(validateRegistration({ ...base, password: 'lettersonly', confirm: 'lettersonly' })).toHaveProperty('password')
    expect(validateRegistration({ ...base, password: 'secret123', confirm: 'secret123' })).toHaveProperty('password')
    expect(validateRegistration({ ...base, password: 'secret123!', confirm: 'secret123!' })).toEqual({})
    expect(validateRegistration({ ...base, password: 'secret123!', confirm: 'other123!' })).toHaveProperty('confirm')
  })
})
