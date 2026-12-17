import api from './api.js'

export const listGoals = (status) => api.get('/goals', { params: status ? { status } : {} }).then((r) => r.data)
export const createGoal = (payload) => api.post('/goals', payload).then((r) => r.data)
export const updateGoal = (id, changes) => api.put(`/goals/${id}`, changes).then((r) => r.data)
export const contributeToGoal = (id, amount) => api.post(`/goals/${id}/contribute`, { amount }).then((r) => r.data)
/** Does not delete: returns { status: 'approval_required', approval } */
export const requestDeleteGoal = (id) => api.delete(`/goals/${id}`).then((r) => r.data)
