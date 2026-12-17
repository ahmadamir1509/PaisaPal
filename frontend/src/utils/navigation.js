// Single source of truth for the sidebar and routes.
// `phase` records which development phase built the page (see docs/requirements-checklist.md).
export const ADMIN_ITEM = { path: '/admin', label: 'Admin', icon: 'shield' }

export const NAV_ITEMS = [
  { path: '/', label: 'Dashboard', icon: 'home', phase: 10, summary: 'Spending, remaining budget, goal progress and alerts at a glance.' },
  { path: '/assistant', label: 'AI Assistant', icon: 'chat', phase: 8, summary: 'Record and query your finances in plain language.' },
  { path: '/expenses', label: 'Expenses', icon: 'receipt', phase: 3, summary: 'Every transaction, with search, filters, edits and safe deletion.' },
  { path: '/budgets', label: 'Budgets', icon: 'wallet', phase: 4, summary: 'Monthly and category limits with 75%, 90% and 100% alerts.' },
  { path: '/goals', label: 'Goals', icon: 'target', phase: 5, summary: 'Savings targets and progress tracking.' },
  { path: '/recurring', label: 'Recurring', icon: 'repeat', phase: 5, summary: 'Rent, bills and subscriptions, recorded only after you confirm.' },
  { path: '/reports', label: 'Reports', icon: 'chart', phase: 10, summary: 'Weekly and monthly analytics calculated from your real records.' },
  { path: '/memory', label: 'Memory', icon: 'brain', phase: 6, summary: 'See, correct and delete what PaisaPal remembers about you.' },
]

