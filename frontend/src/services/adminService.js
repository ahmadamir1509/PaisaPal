import api from './api.js'

const data = (r) => r.data

export const getOverview = () => api.get('/admin/overview').then(data)
export const getUsers = (params) => api.get('/admin/users', { params }).then(data)
export const getUserRecords = (id) => api.get(`/admin/users/${id}`).then(data)
export const getActivity = () => api.get('/admin/activity').then(data)
export const setUserActive = (id, isActive) => api.put(`/admin/users/${id}/status`, { is_active: isActive }).then(data)
/** Returns a pending approval; the user is deleted only after Confirm. */
export const requestDeleteUser = (id) => api.delete(`/admin/users/${id}`).then(data)
