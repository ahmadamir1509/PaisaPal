import api from './api.js'

export const listRecurring = (includeInactive = false) =>
  api.get('/recurring', { params: { include_inactive: includeInactive } }).then((r) => r.data)
export const listDue = () => api.get('/recurring/due').then((r) => r.data)
export const createRecurring = (payload) => api.post('/recurring', payload).then((r) => r.data)
export const updateRecurring = (id, changes) => api.put(`/recurring/${id}`, changes).then((r) => r.data)
/** The user confirms one due occurrence -> a real expense is recorded. */
export const recordOccurrence = (id, payload = {}) => api.post(`/recurring/${id}/record`, payload).then((r) => r.data)
export const skipOccurrence = (id) => api.post(`/recurring/${id}/skip`).then((r) => r.data)
/** Does not deactivate: returns { status: 'approval_required', approval } */
export const requestDeactivateRecurring = (id) => api.delete(`/recurring/${id}`).then((r) => r.data)
