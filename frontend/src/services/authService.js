import api from './api.js'

export const register = (payload) => api.post('/auth/register', payload).then((r) => r.data)
export const login = (payload) => api.post('/auth/login', payload).then((r) => r.data)
export const checkEmail = (email) => api.post('/auth/check-email', { email }).then((r) => r.data)
export const forgotPassword = (email) => api.post('/auth/forgot-password', { email }, { timeout: 30000 }).then((r) => r.data)
export const resetPassword = (payload) => api.post('/auth/reset-password', payload)
export const logout = () => api.post('/auth/logout')
export const getMe = () => api.get('/auth/me').then((r) => r.data)
