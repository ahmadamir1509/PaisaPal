import { useCallback, useEffect, useState } from 'react'
import { fetchHealth } from '../services/healthService.js'
import { getErrorMessage } from '../services/api.js'

async function loadHealth() {
  try {
    const data = await fetchHealth()
    return { status: 'online', data, error: null }
  } catch (err) {
    return { status: 'offline', data: null, error: getErrorMessage(err) }
  }
}

// Calls GET /api/health and exposes { status, data, error, refresh }.
// status is one of: 'loading' | 'online' | 'offline'
export default function useBackendHealth() {
  const [state, setState] = useState({ status: 'loading', data: null, error: null })

  // Initial check when the component mounts
  useEffect(() => {
    let active = true
    loadHealth().then((result) => active && setState(result))
    return () => {
      active = false
    }
  }, [])

  // Manual re-check (button click)
  const refresh = useCallback(async () => {
    setState((s) => ({ ...s, status: 'loading', error: null }))
    setState(await loadHealth())
  }, [])

  return { ...state, refresh }
}
