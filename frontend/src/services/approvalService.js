import api from './api.js'

export const listPendingApprovals = () => api.get('/approvals').then((r) => r.data)
export const approveAction = (id) => api.post(`/approvals/${id}/approve`).then((r) => r.data)
export const rejectAction = (id) => api.post(`/approvals/${id}/reject`).then((r) => r.data)
