import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { CATEGORIES, FREQUENCIES } from '../../utils/constants.js'
import { todayISO } from '../../utils/format.js'
import { validateRecurring } from '../../utils/validation.js'
import { createRecurring, updateRecurring } from '../../services/recurringService.js'
import { getErrorMessage, getFieldErrors } from '../../services/api.js'

const same = (a, b) => String(a ?? '') === String(b ?? '') || (a !== '' && b != null && Number(a) === Number(b))

export default function RecurringFormModal({ item, onClose, onSaved }) {
  const editing = Boolean(item)
  const [form, setForm] = useState(() => ({
    name: item?.name ?? '',
    amount: item ? String(item.amount) : '',
    category: item?.category ?? '',
    frequency: item?.frequency ?? 'monthly',
    start_date: item?.start_date ?? todayISO(),
    next_due_date: item?.next_due_date ?? '',
  }))
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateRecurring(form)
    setErrors(next)
    if (Object.keys(next).length) return
    setSaving(true)
    setServerError('')
    try {
      let result
      if (editing) {
        const fields = { name: form.name.trim(), amount: form.amount, category: form.category, frequency: form.frequency, next_due_date: form.next_due_date }
        const changes = Object.fromEntries(Object.entries(fields).filter(([k, v]) => !same(v, item[k])))
        if (!Object.keys(changes).length) return onClose()
        result = await updateRecurring(item.id, changes)
      } else {
        result = await createRecurring({ name: form.name.trim(), amount: form.amount, category: form.category,
          frequency: form.frequency, start_date: form.start_date })
      }
      onSaved(result)
    } catch (err) {
      setErrors(getFieldErrors(err))
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Modal
      title={editing ? `Edit “${item.name}”` : 'Add recurring expense'}
      description="A reminder template. Nothing is recorded until you confirm each payment."
      onClose={onClose}
      dismissible={!saving}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {serverError && <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">{serverError}</div>}
        <FormField label="Name" placeholder="e.g. House rent, Internet, Netflix" maxLength={100} value={form.name}
          onChange={update('name')} error={errors.name} />
        <div className="grid gap-5 sm:grid-cols-2">
          <FormField label="Amount (Rs.)" inputMode="decimal" placeholder="40000" value={form.amount}
            onChange={update('amount')} error={errors.amount} />
          <FormField as="select" label="How often" value={form.frequency} onChange={update('frequency')} error={errors.frequency}>
            {FREQUENCIES.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </FormField>
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          <FormField as="select" label="Category" value={form.category} onChange={update('category')} error={errors.category}>
            <option value="">Choose…</option>
            {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
          </FormField>
          {editing ? (
            <FormField label="Next due date" type="date" min={item.start_date} value={form.next_due_date}
              onChange={update('next_due_date')} error={errors.next_due_date} />
          ) : (
            <FormField label="First due date" type="date" value={form.start_date} onChange={update('start_date')}
              error={errors.start_date} hint="Monthly items repeat on this day of the month." />
          )}
        </div>
        <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving…' : editing ? 'Save changes' : 'Add'}</button>
        </div>
      </form>
    </Modal>
  )
}
