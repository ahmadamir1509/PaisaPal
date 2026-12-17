import api from './api.js'

// Every AI request goes to OUR backend; the Gemini key never reaches the browser.
/** { configured, model, fallback_model, calls, failures, last_ok_at, last_error, last_error_at } (no Gemini call) */
export const getAiStatus = () => api.get('/ai/status').then((r) => r.data)
/** Makes one tiny real Gemini call: { ok, model, latency_ms, message } */
export const checkAi = () => api.post('/ai/check', null, { timeout: 120000 }).then((r) => r.data)
/** { category, confidence, reason, source: 'gemini' | 'cache', model } */
export const suggestCategory = (description) =>
  api.post('/ai/categorize', { description }, { timeout: 120000 }).then((r) => r.data)
