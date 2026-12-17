import { describe, expect, it } from 'vitest'
import { validateMemory } from '../utils/validation.js'

const income = { key: 'monthly_income', label: 'Monthly income', value_type: 'amount', example: '85000', minimum: 1, maximum: 100000000 }
const day = { key: 'salary_day', label: 'Salary day', value_type: 'number', example: '1', minimum: 1, maximum: 31 }
const style = { key: 'budget_style', label: 'Alert style', value_type: 'text', example: 'balanced', choices: ['strict', 'balanced', 'relaxed'] }

describe('validateMemory', () => {
  it('accepts amounts written the Pakistani way', () => {
    expect(validateMemory({ value: 'Rs. 85,000' }, income)).toEqual({})
    expect(validateMemory({ value: '85000.50' }, income)).toEqual({})
  })
  it('rejects bad amounts', () => {
    for (const value of ['', 'abc', '-5', '0', '1.234']) expect(validateMemory({ value }, income).value).toBeTruthy()
  })
  it('checks number ranges', () => {
    expect(validateMemory({ value: '15' }, day)).toEqual({})
    expect(validateMemory({ value: '32' }, day).value).toMatch(/at most 31/)
  })
  it('checks choices', () => {
    expect(validateMemory({ value: 'strict' }, style)).toEqual({})
    expect(validateMemory({ value: 'wild' }, style).value).toBeTruthy()
  })
  it('custom notes need a label with letters and a short value', () => {
    expect(validateMemory({ label: 'Favourite store', value: 'Imtiaz' }, null)).toEqual({})
    expect(validateMemory({ label: '123', value: 'x' }, null).label).toBeTruthy()
    expect(validateMemory({ label: 'Note', value: 'x'.repeat(201) }, null).value).toBeTruthy()
  })
})
