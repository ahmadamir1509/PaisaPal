import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { recordOccurrence } from '../../services/recurringService.js'
import { getErrorMessage } from '../../services/api.js'
import { checkAmount } from '../../utils/validation.js'
import { formatDate, formatPKR } from '../../utils/format.js'

/** The human confirmation step: only this turns a recurring reminder into a real expense. */
export default function RecordModal({ item, onClose, onSaved }) {
  const [amount, setAmount] = useState(String(item.amount))
  const [description, setDescription] = useState(item.name)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    const problem = checkAmount(amount)
    setError(problem || '')
    if (problem) return
    setSaving(true)
    try {
      const payload = { description: description.trim() || item.name }
      if (Number(amount) !== item.amount) payload.amount = amount.trim()
      onSaved(await recordOccurrence(item.id, payload))
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Modal
      title={`Record “${item.name}”`}
      description={`Adds one ${item.category} expense dated ${formatDate(item.next_due_date)}.`}
      onClose={onClose}
      size="sm"
      dismissible={!saving}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <FormField label="Amount paid (Rs.)" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)}
          error={error} hint={`Usual amount: ${formatPKR(item.amount)}. Change it if this bill was different.`} />
        <FormField label="Description" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Recording…' : 'Record expense'}</button>
        </div>
      </form>
    </Modal>
  )
}
