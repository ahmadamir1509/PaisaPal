import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import ApprovalDialog, { APPROVALS_CHANGED } from './ApprovalDialog.jsx'
import Icon from './Icon.jsx'
import { listPendingApprovals } from '../services/approvalService.js'

/**
 * Reminds the user of actions still waiting for their decision (e.g. a deletion the
 * assistant prepared before they navigated away). Nothing runs until they click Confirm.
 * After a decision, onDecided() lets the layout refresh the page underneath.
 */
export default function PendingApprovals({ onDecided }) {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(null)
  const location = useLocation()

  const refresh = useCallback(() => {
    listPendingApprovals().then(setItems).catch(() => setItems([]))
  }, [])

  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 30000)
    window.addEventListener(APPROVALS_CHANGED, refresh)
    return () => {
      clearInterval(t)
      window.removeEventListener(APPROVALS_CHANGED, refresh)
    }
  }, [refresh, location.pathname])

  if (items.length === 0 && !open) return null

  function decided() {
    setOpen(null)
    refresh()
    onDecided?.()
  }

  return (
    <>
      {items.length > 0 && (
        <section className="mb-6 rounded-card bg-brand-pale p-4 neu" aria-label="Waiting for your confirmation">
          <p className="flex items-center gap-2 text-sm font-semibold text-brand-deep">
            <Icon name="alert" className="h-4 w-4" />
            {items.length === 1 ? '1 action is' : `${items.length} actions are`} waiting for your confirmation. Nothing has been changed yet.
          </p>
          <ul className="mt-3 space-y-2">
            {items.map((a) => (
              <li key={a.id} className="flex flex-col gap-2 rounded-2xl bg-canvas px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <span className="text-sm text-ink">{a.summary}</span>
                <button type="button" className="btn-outline shrink-0 py-1.5 text-sm" onClick={() => setOpen(a)}>
                  Review
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {open && <ApprovalDialog approval={open} onDone={decided} onCancel={decided} />}
    </>
  )
}
