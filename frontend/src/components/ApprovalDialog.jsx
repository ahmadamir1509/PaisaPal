import { useEffect, useState } from 'react'
import Modal from './Modal.jsx'
import Icon from './Icon.jsx'
import { approveAction, rejectAction } from '../services/approvalService.js'
import { getErrorMessage } from '../services/api.js'

function useCountdown(expiresAt) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const seconds = Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000))
  return { seconds, label: `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}` }
}

/** Fired after any approval is decided, so the "waiting for confirmation" banner refreshes. */
export const APPROVALS_CHANGED = 'paisapal:approvals-changed'
const announce = () => window.dispatchEvent(new Event(APPROVALS_CHANGED))

/**
 * Human-in-the-loop confirmation. Shows exactly what the server will do
 * (approval.summary) and runs it ONLY when the user clicks the confirm button.
 */
export default function ApprovalDialog({ approval, confirmLabel = 'Confirm', warning = 'This cannot be undone.', onDone, onCancel }) {
  const { seconds, label } = useCountdown(approval.expires_at)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [closed, setClosed] = useState(false) // the server refused it for good (changed, expired, already handled)
  const expired = seconds === 0

  async function confirm() {
    setBusy(true)
    setError('')
    try {
      const result = await approveAction(approval.id)
      announce()
      onDone(result)
    } catch (err) {
      setError(getErrorMessage(err))
      if ([404, 409].includes(err?.response?.status)) {
        setClosed(true)
        announce()
      }
      setBusy(false)
    }
  }

  async function cancel() {
    if (!expired && !closed) {
      // Record the "no" before closing, so whatever reloads next sees it. A network hiccup is
      // ignored: the request then simply expires and nothing is changed.
      setBusy(true)
      await rejectAction(approval.id).then(announce, () => {})
    }
    onCancel()
  }

  return (
    <Modal title="Please confirm" onClose={cancel} size="sm" dismissible={!busy}>
      <div className="flex gap-4 rounded-2xl bg-negative-pale p-4">
        <Icon name="alert" className="h-5 w-5 shrink-0 text-negative-deep" />
        <div>
          <p className="text-sm font-semibold text-negative-deep">{warning}</p>
          <p className="mt-1 text-sm text-ink">{approval.summary}</p>
        </div>
      </div>

      <p className="mt-4 text-sm text-body" aria-live="polite">
        {closed ? 'This request is closed.' : expired ? 'This request has expired. Close and try again.' : `This request expires in ${label}.`}
      </p>

      {error && (
        <p className="mt-3 text-sm text-negative-deep" role="alert">
          {error}
        </p>
      )}

      <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
        <button type="button" className="btn-secondary" onClick={cancel} disabled={busy}>
          {closed || expired ? 'Close' : 'Cancel'}
        </button>
        <button type="button" className="btn-danger" onClick={confirm} disabled={busy || expired || closed}>
          {busy ? 'Working…' : confirmLabel}
        </button>
      </div>
    </Modal>
  )
}
