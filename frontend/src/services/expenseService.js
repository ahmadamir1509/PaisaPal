import api from './api.js'

/** Drop empty filter values so they are not sent as "" */
const clean = (params) => Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))

export const listExpenses = (filters) => api.get('/expenses', { params: clean(filters) }).then((r) => r.data)

export const getTotals = (period, range = {}) =>
  api.get('/expenses/totals', { params: clean({ period, ...range }) }).then((r) => r.data)

export const createExpense = (payload, requestKey) =>
  api.post('/expenses', payload, { headers: { 'Idempotency-Key': requestKey } }).then((r) => r.data)

export const updateExpense = (id, changes) => api.put(`/expenses/${id}`, changes).then((r) => r.data)

/** Does not delete: returns { status: 'approval_required', approval } */
export const requestDeleteExpense = (id) => api.delete(`/expenses/${id}`).then((r) => r.data)
