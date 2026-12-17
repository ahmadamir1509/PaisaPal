import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { TOKEN_KEY } from '../services/api.js'
import * as authService from '../services/authService.js'

const AuthContext = createContext(null)

/**
 * Holds the logged-in user for the whole app.
 * status: 'checking' (verifying a saved token) | 'authenticated' | 'anonymous'
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState(() => (sessionStorage.getItem(TOKEN_KEY) ? 'checking' : 'anonymous'))

  const clearSession = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY)
    setUser(null)
    setStatus('anonymous')
  }, [])

  // On page load: if a token was saved in this tab, ask the backend who it belongs to.
  useEffect(() => {
    if (!sessionStorage.getItem(TOKEN_KEY)) return
    let active = true
    authService
      .getMe()
      .then((me) => {
        if (!active) return
        setUser(me)
        setStatus('authenticated')
      })
      .catch(() => active && clearSession())
    return () => {
      active = false
    }
  }, [clearSession])

  // Any 401 from the API (expired or revoked token) logs the user out.
  useEffect(() => {
    window.addEventListener('paisapal:unauthorized', clearSession)
    return () => window.removeEventListener('paisapal:unauthorized', clearSession)
  }, [clearSession])

  const login = useCallback(async (email, password) => {
    const data = await authService.login({ email, password })
    sessionStorage.setItem(TOKEN_KEY, data.access_token)
    setUser(data.user)
    setStatus('authenticated')
    return data.user
  }, [])

  const register = useCallback(
    async (fullName, email, password) => {
      await authService.register({ full_name: fullName, email, password })
      return login(email, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await authService.logout() // revoke the token on the server
    } finally {
      clearSession()
    }
  }, [clearSession])

  const value = useMemo(() => ({ user, status, login, register, logout }), [user, status, login, register, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

/** Where an account goes after logging in: the page it was sent away from, else its own start page. */
// eslint-disable-next-line react-refresh/only-export-components
export const homeFor = (user, from) => (from && from !== '/' ? from : user?.role === 'admin' ? '/admin' : '/')

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
