import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { BUDGET_CATEGORIES, DEFAULT_THRESHOLDS, OVERALL } from '../../utils/constants.js'
import { formatMonth } from '../../utils/format.js'
import { parseThresholds, validateBudget } from '../../utils/validation.js'
import { createBudget, updateBudget } from '../../services/budgetService.js'
import { getErrorMessage, getFieldErrors } from '../../services/api.js'

/**
 * Create (budget = null) or edit a monthly budget.
 * `taken` lists categories that already have a budget this month, so the form
 * cannot create a duplicate (the backend would also refuse with 409).
 */
export default function BudgetFormModal({ month, budget, preset, taken = [], onClose, onSaved }) {
  const editing = Boolean(budget)
  const [form, setForm] = useState(() => ({
    category: budget?.category ?? preset?.category ?? '',
    amount: budget ? String(budget.amount) : '',
    thresholds: (budget?.alert_thresholds ?? DEFAULT_THRESHOLDS).join(', '),
  }))
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateBudget(form)
    setErrors(next)
    if (Object.keys(next).length) return

    const thresholds = parseThresholds(form.thresholds)
    setSaving(true)
    setServerError('')
    try {
      const result = editing
        ? await updateBudget(budget.id, { amount: form.amount.trim(), alert_thresholds: thresholds })
        : await createBudget({ month, category: form.category, amount: form.amount.trim(), alert_thresholds: thresholds })
      onSaved(result)
    } catch (err) {
      setErrors(getFieldErrors(err))
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  const available = BUDGET_CATEGORIES.filter((c) => !taken.includes(c) || c === budget?.category)

  return (
    <Modal
      title={editing ? `Edit ${budget.category === OVERALL ? 'overall' : budget.category} budget` : 'Set a budget'}
      description={`For ${formatMonth(month)}. Amounts are in Pakistani Rupees (PKR).`}
      onClose={onClose}
      dismissible={!saving}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {serverError && (
          <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
            {serverError}
          </div>
        )}

        <FormField
          as="select"
          label="Budget for"
          value={form.category}
          onChange={update('category')}
          error={errors.category}
          disabled={editing}
        >
          <option value="">Choose…</option>
          {available.map((c) => (
            <option key={c} value={c}>
              {c === OVERALL ? 'Overall monthly budget' : c}
            </option>
          ))}
        </FormField>

        <FormField
          label="Monthly limit (Rs.)"
          inputMode="decimal"
          placeholder="10000"
          value={form.amount}
          onChange={update('amount')}
          error={errors.amount}
        />

        <FormField
          label="Alert me at (% used)"
          value={form.thresholds}
          onChange={update('thresholds')}
          error={errors.thresholds}
          hint="Comma-separated. The default is 75, 90, 100."
        />

        <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : editing ? 'Save changes' : 'Set budget'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
