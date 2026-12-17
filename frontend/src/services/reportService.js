import api from './api.js'

// Every figure is calculated by the backend from your own records (never by the AI).
export const getDashboard = () => api.get('/reports/dashboard').then((r) => r.data)
export const getWeeklyReport = (weekOf) => api.get('/reports/weekly', { params: { week_of: weekOf } }).then((r) => r.data)
export const getMonthlyReport = (month) => api.get('/reports/monthly', { params: { month } }).then((r) => r.data)
