import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import CategorySuggest from './CategorySuggest.jsx'
import { CATEGORIES, TRANSACTION_TYPES } from '../../utils/constants.js'
import { newRequestKey, todayISO } from '../../utils/format.js'
import { createExpense, updateExpense } from '../../services/expenseService.js'
import { getErrorMessage, getFieldErrors } from '../../services/api.js'
import { validateExpense } from '../../utils/validation.js'

const EMPTY = { amount: '', category: '', description: '', transaction_date: '', transaction_type: 'expense' }

/** Add (expense = null) or edit (expense = existing record). */
export default function ExpenseFormModal({ expense, onClose, onSaved }) {
  const editing = Boolean(expense)
  const [form, setForm] = useState(() =>
    editing
      ? {
          amount: String(expense.amount),
          category: expense.category,
          description: expense.description,
          transaction_date: expense.transaction_date,
          transaction_type: expense.transaction_type,
        }
      : { ...EMPTY, transaction_date: todayISO() },
  )
  // One key per opened form: a double-click or retry cannot create two expenses.
  const [requestKey] = useState(newRequestKey)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [saving, setSaving] = useState(false)

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateExpense(form)
    setErrors(next)
    if (Object.keys(next).length) return

    const payload = { ...form, amount: form.amount.trim(), description: form.description.trim() }
    setSaving(true)
    setServerError('')
    try {
      let result
      if (editing) {
        // Send only what changed
        const changes = Object.fromEntries(
          Object.entries(payload).filter(([k, v]) => String(v) !== String(expense[k] ?? '')),
        )
        if (Object.keys(changes).length === 0) return onClose()
        result = await updateExpense(expense.id, changes)
      } else {
        result = await createExpense(payload, requestKey)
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
      title={editing ? `Edit expense #${expense.id}` : 'Add expense'}
      description={editing ? 'Correct any detail. Only changed fields are saved.' : 'Amounts are in Pakistani Rupees (PKR).'}
      onClose={onClose}
      dismissible={!saving}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {serverError && (
          <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
            {serverError}
          </div>
        )}

        <fieldset>
          <legend className="field-label">Type</legend>
          <div className="inline-flex rounded-full neu-inset-sm p-1">
            {TRANSACTION_TYPES.map((t) => (
              <label
                key={t.value}
                className={`cursor-pointer rounded-full px-5 py-2 text-sm font-semibold transition-colors ${
                  form.transaction_type === t.value ? 'neu-sm text-ink' : 'text-body hover:text-ink'
                }`}
              >
                <input
                  type="radio"
                  name="transaction_type"
                  value={t.value}
                  checked={form.transaction_type === t.value}
                  onChange={update('transaction_type')}
                  className="sr-only"
                />
                {t.label}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="grid gap-5 sm:grid-cols-2">
          <FormField
            label="Amount (Rs.)"
            inputMode="decimal"
            placeholder="850"
            value={form.amount}
            onChange={update('amount')}
            error={errors.amount}
          />
          <FormField
            label="Date"
            type="date"
            max={todayISO()}
            value={form.transaction_date}
            onChange={update('transaction_date')}
            error={errors.transaction_date}
          />
        </div>

        <FormField
          label="Description (optional)"
          placeholder="e.g. Vegetables and fruits"
          maxLength={500}
          value={form.description}
          onChange={update('description')}
          error={errors.description}
        />

        <div className="space-y-2">
          <FormField as="select" label="Category" value={form.category} onChange={update('category')} error={errors.category}>
            <option value="">Choose a category</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </FormField>
          <CategorySuggest description={form.description} onPick={(category) => setForm((f) => ({ ...f, category }))} />
        </div>

        <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : editing ? 'Save changes' : 'Add expense'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
