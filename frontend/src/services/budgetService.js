import api from './api.js'

export const listBudgets = (month) => api.get('/budgets', { params: { month } }).then((r) => r.data)
export const getBudgetSummary = (month) => api.get('/budgets/summary', { params: { month } }).then((r) => r.data)
export const createBudget = (payload) => api.post('/budgets', payload).then((r) => r.data)
export const updateBudget = (id, changes) => api.put(`/budgets/${id}`, changes).then((r) => r.data)
export const copyBudgets = (fromMonth, toMonth) =>
  api.post('/budgets/copy', { from_month: fromMonth, to_month: toMonth }).then((r) => r.data)
/** Does not delete: returns { status: 'approval_required', approval } */
export const requestDeleteBudget = (id) => api.delete(`/budgets/${id}`).then((r) => r.data)
