import api from './api.js'

export async function fetchHealth() {
  const startedAt = performance.now()
  const { data } = await api.get('/health')
  return { ...data, latencyMs: Math.round(performance.now() - startedAt) }
}
