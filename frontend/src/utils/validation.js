// Client-side validation. Gives instant feedback; the backend validates again (the backend is the authority).
import { CATEGORIES } from './constants.js'
import { todayISO } from './format.js'

export const isEmail = (email) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.trim())

// Same rules as backend/schemas/auth.py
export function passwordProblem(password) {
  if (password.length < 8) return 'Use at least 8 characters.'
  if (!/\p{L}/u.test(password) || !/\p{Nd}/u.test(password)) return 'Include at least one letter and one number.'
  if (!/[^\p{L}\p{N}\s]/u.test(password)) return 'Include at least one special character, like ! @ # or $.'
  return undefined
}

export function validateRegistration({ fullName, email, password, confirm }) {
  const errors = {}
  if (!fullName.trim()) errors.fullName = 'Enter your name.'
  if (!isEmail(email)) errors.email = 'Enter a valid email address.'
  const problem = passwordProblem(password)
  if (problem) errors.password = problem
  if (confirm !== password) errors.confirm = 'Passwords do not match.'
  return errors
}

// Mirrors backend/schemas/expense.py so users get instant feedback.
export function validateExpense(form, today = todayISO()) {
  const errors = {}
  const amount = Number(form.amount)
  if (form.amount === '' || Number.isNaN(amount)) errors.amount = 'Enter an amount.'
  else if (amount <= 0) errors.amount = 'Amount must be greater than zero.'
  else if (!/^\d+(\.\d{1,2})?$/.test(String(form.amount).trim())) errors.amount = 'Use at most 2 decimal places.'
  else if (amount > 100_000_000) errors.amount = 'Amount is unrealistically large.'
  if (!CATEGORIES.includes(form.category)) errors.category = 'Choose a category.'
  if (!form.transaction_date) errors.transaction_date = 'Choose a date.'
  else if (form.transaction_date > today) errors.transaction_date = 'Date cannot be in the future.'
  if (form.description.length > 500) errors.description = 'Keep the description under 500 characters.'
  return errors
}

/** "75, 90,100" -> [75, 90, 100]; returns null if invalid */
export function parseThresholds(text) {
  const parts = String(text).split(/[\s,]+/).filter(Boolean)
  if (parts.length === 0 || parts.length > 5) return null
  const nums = parts.map(Number)
  if (nums.some((n) => !Number.isInteger(n) || n < 1 || n > 200)) return null
  return [...new Set(nums)].sort((a, b) => a - b)
}

// Mirrors backend/schemas/budget.py
export function validateBudget(form) {
  const errors = {}
  if (!form.category) errors.category = 'Choose a category.'
  const amount = Number(form.amount)
  if (form.amount === '' || Number.isNaN(amount)) errors.amount = 'Enter an amount.'
  else if (amount < 0) errors.amount = 'Budget cannot be negative.'
  else if (!/^\d+(\.\d{1,2})?$/.test(String(form.amount).trim())) errors.amount = 'Use at most 2 decimal places.'
  else if (amount > 100_000_000) errors.amount = 'Amount is unrealistically large.'
  if (parseThresholds(form.thresholds) === null) errors.thresholds = 'Use 1–5 whole percentages between 1 and 200, e.g. 75, 90, 100.'
  return errors
}

function checkAmount(value, { allowZero = false, required = true } = {}) {
  if (value === '' || value == null) return required ? 'Enter an amount.' : null
  const n = Number(value)
  if (Number.isNaN(n)) return 'Enter a number.'
  if (allowZero ? n < 0 : n <= 0) return allowZero ? 'Cannot be negative.' : 'Must be greater than zero.'
  if (!/^\d+(\.\d{1,2})?$/.test(String(value).trim())) return 'Use at most 2 decimal places.'
  if (n > 100_000_000) return 'Amount is unrealistically large.'
  return null
}

// Mirrors backend/schemas/goal.py
export function validateGoal(form, today = todayISO()) {
  const errors = {}
  if (!form.name.trim()) errors.name = 'Give the goal a name.'
  if (form.goal_type === 'spending_reduction') {
    if (!CATEGORIES.includes(form.category)) errors.category = 'Choose a category.'
    const p = Number(form.target_percent)
    if (form.target_percent === '' || Number.isNaN(p) || p <= 0 || p > 100) errors.target_percent = 'Enter a percentage between 1 and 100.'
  } else {
    const a = checkAmount(form.target_amount)
    if (a) errors.target_amount = a
  }
  if (form.goal_type === 'savings_target') {
    const c = checkAmount(form.current_amount, { allowZero: true, required: false })
    if (c) errors.current_amount = c
  }
  if (form.target_date && form.target_date < today && form.isNew) errors.target_date = 'Target date cannot be in the past.'
  return errors
}

// Mirrors backend/schemas/recurring.py
export function validateRecurring(form) {
  const errors = {}
  if (!form.name.trim()) errors.name = 'Give it a name, e.g. Rent.'
  const a = checkAmount(form.amount)
  if (a) errors.amount = a
  if (!CATEGORIES.includes(form.category)) errors.category = 'Choose a category.'
  if (!['daily', 'weekly', 'monthly', 'yearly'].includes(form.frequency)) errors.frequency = 'Choose how often.'
  if (!form.start_date) errors.start_date = 'Choose a start date.'
  if (form.next_due_date && form.start_date && form.next_due_date < form.start_date) errors.next_due_date = 'Cannot be before the start date.'
  return errors
}

export { checkAmount }

// Mirrors memory/memory_manager.py normalise_value(). `spec` is a catalog entry, or null for a custom note.
export function validateMemory({ label, value }, spec) {
  const errors = {}
  if (!spec && !/[a-z]/i.test(label || '')) errors.label = 'Say what this is, e.g. Favourite store.'
  const v = String(value ?? '').trim()
  if (!v) errors.value = 'Please enter a value.'
  else if (v.length > 200) errors.value = 'Keep it under 200 characters.'
  else if (spec?.value_type === 'amount') {
    const a = checkAmount(v.replace(/^(rs\.?|pkr)\s*/i, '').replace(/,/g, ''))
    if (a) errors.value = a
  } else if (spec?.value_type === 'number') {
    const n = Number(v)
    if (v === '' || Number.isNaN(n)) errors.value = `Enter a number, e.g. ${spec.example}.`
    else if (spec.minimum != null && n < spec.minimum) errors.value = `Must be at least ${spec.minimum}.`
    else if (spec.maximum != null && n > spec.maximum) errors.value = `Must be at most ${spec.maximum}.`
  } else if (spec?.choices && !spec.choices.includes(v.toLowerCase())) {
    errors.value = 'Choose one of the options.'
  }
  return errors
}
