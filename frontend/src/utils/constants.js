// Must match backend/database/models.py -> Category
export const CATEGORIES = [
  'Food',
  'Groceries',
  'Transport',
  'Shopping',
  'Bills',
  'Healthcare',
  'Education',
  'Entertainment',
  'Rent',
  'Utilities',
  'Savings',
  'Other',
]

export const TRANSACTION_TYPES = [
  { value: 'expense', label: 'Expense' },
  { value: 'income', label: 'Income' },
]

export const EMPTY_FILTERS = { search: '', category: '', transaction_type: '', date_from: '', date_to: '', sort: 'newest' }

export const OVERALL = 'Overall'
export const BUDGET_CATEGORIES = [OVERALL, ...CATEGORIES]
export const DEFAULT_THRESHOLDS = [75, 90, 100]

// Visual style per budget level (from backend calculate_budget). The palette colours are NOT used for status.
export const LEVEL_STYLES = {
  ok: { label: 'On track', bar: 'bg-positive', text: 'text-positive-deep', badge: 'bg-positive-pale text-positive-deep' },
  warning: { label: 'Heads up', bar: 'bg-warning', text: 'text-warning-deep', badge: 'bg-warning-pale text-warning-deep' },
  critical: { label: 'Almost used', bar: 'bg-warning-deep', text: 'text-warning-deep', badge: 'bg-warning-pale text-warning-deep' },
  exceeded: { label: 'Over budget', bar: 'bg-negative', text: 'text-negative-deep', badge: 'bg-negative-pale text-negative-deep' },
}

export const GOAL_TYPES = [
  {
    value: 'savings_target',
    label: 'Save for something',
    example: 'Save Rs. 50,000 for a laptop',
    help: 'Log what you put aside; PaisaPal tracks how close you are.',
  },
  {
    value: 'monthly_savings',
    label: 'Save every month',
    example: 'Save Rs. 10,000 every month',
    help: 'Progress = this month’s expenses recorded under the Savings category.',
  },
  {
    value: 'spending_reduction',
    label: 'Spend less',
    example: 'Reduce shopping expenses by 20%',
    help: 'This month’s spending is compared with last month’s.',
  },
]

export const GOAL_STATE_STYLES = {
  achieved: { label: 'Achieved', badge: 'bg-positive-pale text-positive-deep', bar: 'bg-positive' },
  on_track: { label: 'On track', badge: 'bg-positive-pale text-positive-deep', bar: 'bg-positive' },
  in_progress: { label: 'In progress', badge: 'bg-sage text-ink', bar: 'bg-brand' },
  behind: { label: 'Over limit', badge: 'bg-negative-pale text-negative-deep', bar: 'bg-negative' },
  overdue: { label: 'Past target date', badge: 'bg-warning-pale text-warning-deep', bar: 'bg-warning-deep' },
  no_baseline: { label: 'Needs last month’s data', badge: 'bg-sage text-body', bar: 'bg-mute' },
}

export const FREQUENCIES = [
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
]

export const DUE_STATE_STYLES = {
  overdue: { label: 'Overdue', badge: 'bg-negative-pale text-negative-deep' },
  due_today: { label: 'Due today', badge: 'bg-warning-pale text-warning-deep' },
  upcoming: { label: 'Upcoming', badge: 'bg-sage text-ink' },
  inactive: { label: 'Stopped', badge: 'bg-sage text-mute' },
}
