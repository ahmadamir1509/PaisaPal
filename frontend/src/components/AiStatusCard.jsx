import { useEffect, useState } from 'react'
import Icon from './Icon.jsx'
import Spinner from './Spinner.jsx'
import { checkAi, getAiStatus } from '../services/aiService.js'
import { getErrorMessage } from '../services/api.js'

function Row({ label, children }) {
  return (
    <div className="flex items-center justify-between gap-4 border-t border-sage py-3 text-sm">
      <dt className="text-body">{label}</dt>
      <dd className="text-right font-semibold text-ink">{children}</dd>
    </div>
  )
}

/** Shows whether Gemini is set up on the server and lets the user make one real test call. */
export default function AiStatusCard() {
  const [status, setStatus] = useState(null)
  const [error, setError] = useState('')
  const [check, setCheck] = useState({ state: 'idle', message: '' })

  useEffect(() => {
    let active = true
    getAiStatus()
      .then((s) => active && setStatus(s))
      .catch((err) => active && setError(getErrorMessage(err)))
    return () => {
      active = false
    }
  }, [])

  async function test() {
    setCheck({ state: 'loading', message: '' })
    try {
      const res = await checkAi()
      setCheck({ state: 'ok', message: res.message })
    } catch (err) {
      setCheck({ state: 'error', message: getErrorMessage(err) })
    }
    getAiStatus().then(setStatus).catch(() => {})
  }

  return (
    <section className="card" aria-labelledby="ai-status-title">
      <p className="eyebrow">Google Gemini</p>
      <h2 id="ai-status-title" className="mt-1 text-xl font-semibold text-ink">AI connection</h2>
      <p className="mt-1 text-sm text-body">All AI requests go through the PaisaPal server. Your API key never reaches this browser.</p>

      {error ? (
        <p className="mt-4 text-sm text-negative-deep" role="alert">{error}</p>
      ) : !status ? (
        <Spinner className="mt-4" label="Checking…" />
      ) : (
        <dl className="mt-4">
          <Row label="Status">
            {status.configured ? <span className="text-positive-deep">Configured</span> : <span className="text-warning-deep">Not set up</span>}
          </Row>
          {status.configured && <Row label="Model">{status.model}</Row>}
          {status.fallback_model && <Row label="Fallback model">{status.fallback_model}</Row>}
          <Row label="Calls since server start">
            {status.calls}{status.failures ? <span className="text-warning-deep"> ({status.failures} failed)</span> : null}
          </Row>
        </dl>
      )}

      {check.state === 'ok' && (
        <p className="mt-3 rounded-2xl bg-positive-pale px-4 py-3 text-sm text-positive-deep" role="status">{check.message}</p>
      )}
      {check.state === 'error' && (
        <p className="mt-3 rounded-2xl bg-negative-pale px-4 py-3 text-sm text-negative-deep" role="alert">{check.message}</p>
      )}

      <button type="button" className="btn-outline mt-5 w-full" onClick={test} disabled={check.state === 'loading' || !status?.configured}>
        <Icon name="chat" className="h-4 w-4" />
        {check.state === 'loading' ? 'Asking Gemini…' : 'Test AI connection'}
      </button>
    </section>
  )
}
