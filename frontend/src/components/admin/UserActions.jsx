import { useState } from 'react'
import ApprovalDialog from '../ApprovalDialog.jsx'
import Icon from '../Icon.jsx'
import { requestDeleteUser, setUserActive } from '../../services/adminService.js'
import { getErrorMessage } from '../../services/api.js'

/** Buttons for one account. `show(message, tone)` reports the result; `onChanged(kind)` lets the page reload. */
export default function UserActions({ user, show, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [approval, setApproval] = useState(null)
  if (user.role === 'admin') return <span className="text-xs text-mute">Administrator</span>

  async function run(action) {
    setBusy(true)
    try {
      await action()
    } catch (err) {
      show(getErrorMessage(err), 'negative')
    } finally {
      setBusy(false)
    }
  }

  const toggle = () => run(async () => {
    await setUserActive(user.id, !user.is_active)
    show(user.is_active ? `${user.full_name} is disabled and was logged out.` : `${user.full_name} can log in again.`)
    onChanged('status')
  })

  return (
    <div className="flex flex-wrap items-center gap-1">
      <button type="button" className="btn-ghost" disabled={busy} onClick={toggle} aria-label={`${user.is_active ? 'Disable' : 'Enable'} ${user.full_name}`}>
        {user.is_active ? 'Disable' : 'Enable'}
      </button>
      <button type="button" className="btn-ghost hover:bg-negative-pale hover:text-negative-deep" disabled={busy}
        onClick={() => run(async () => setApproval(await requestDeleteUser(user.id)))} aria-label={`Delete ${user.full_name}`}>
        <Icon name="trash" className="h-4 w-4" />
      </button>

      {approval && (
        <ApprovalDialog approval={approval} confirmLabel="Delete user" onCancel={() => setApproval(null)}
          onDone={(result) => { setApproval(null); show(result.message); onChanged('deleted') }} />
      )}
    </div>
  )
}
