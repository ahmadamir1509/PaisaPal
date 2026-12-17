import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { contributeToGoal } from '../../services/goalService.js'
import { getErrorMessage } from '../../services/api.js'
import { checkAmount } from '../../utils/validation.js'
import { formatPKR } from '../../utils/format.js'

export default function ContributeModal({ goal, onClose, onSaved }) {
  const [amount, setAmount] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const remaining = goal.progress.remaining

  async function handleSubmit(e) {
    e.preventDefault()
    const problem = checkAmount(amount)
    setError(problem || '')
    if (problem) return
    setSaving(true)
    try {
      onSaved(await contributeToGoal(goal.id, amount.trim()))
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Modal title={`Add to “${goal.name}”`} description={`${formatPKR(remaining)} still to save.`} onClose={onClose} size="sm" dismissible={!saving}>
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <FormField label="Amount saved (Rs.)" inputMode="decimal" placeholder="5000" value={amount}
          onChange={(e) => setAmount(e.target.value)} error={error} />
        <div className="flex flex-wrap gap-2">
          {[1000, 5000, remaining].filter((v, i, a) => v > 0 && a.indexOf(v) === i).map((v) => (
            <button key={v} type="button" className="btn-ghost neu-sm" onClick={() => setAmount(String(v))}>
              {v === remaining ? `All remaining (${formatPKR(v)})` : formatPKR(v)}
            </button>
          ))}
        </div>
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Add'}</button>
        </div>
      </form>
    </Modal>
  )
}
