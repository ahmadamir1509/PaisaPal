import axios from 'axios'

// The frontend only knows the backend URL. It never holds the Gemini key.
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api'
export const TOKEN_KEY = 'paisapal_token'

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
})

// Attach the login token to every request.
// sessionStorage is cleared when the browser tab closes (safer than localStorage).
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// If the server says the session is no longer valid, tell AuthContext to log out.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || ''
    if (error.response?.status === 401 && !url.startsWith('/auth/login')) {
      window.dispatchEvent(new Event('paisapal:unauthorized'))
    }
    return Promise.reject(error)
  },
)

// Turn any Axios error into one readable message for the UI.
export function getErrorMessage(error) {
  if (error?.response) {
    const detail = error.response.data?.detail
    if (typeof detail === 'string') return detail
    return `The server responded with an error (HTTP ${error.response.status}).`
  }
  if (error?.code === 'ECONNABORTED') return 'The server took too long to respond.'
  return 'Cannot reach the PaisaPal backend. Make sure it is running on port 8000.'
}

/** Field-level errors from the backend's 422 responses: { amount: "...", category: "..." } */
export function getFieldErrors(error) {
  const list = error?.response?.data?.errors
  if (!Array.isArray(list)) return {}
  return Object.fromEntries(list.filter((e) => e.field).map((e) => [e.field.split('.')[0], e.message]))
}

export default api
