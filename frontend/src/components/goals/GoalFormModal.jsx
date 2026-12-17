import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { CATEGORIES, GOAL_TYPES } from '../../utils/constants.js'
import { todayISO } from '../../utils/format.js'
import { validateGoal } from '../../utils/validation.js'
import { createGoal, updateGoal } from '../../services/goalService.js'
import { getErrorMessage, getFieldErrors } from '../../services/api.js'

const str = (v) => (v == null ? '' : String(v))
/** "50000" and 50000.0 are the same value; '' and null are both "empty". */
const same = (a, b) => str(a) === str(b) || (str(a) !== '' && str(b) !== '' && Number(a) === Number(b))

/** Create a goal (goal = null, optional preset) or edit an existing one. */
export default function GoalFormModal({ goal, preset, onClose, onSaved }) {
  const editing = Boolean(goal)
  const [form, setForm] = useState(() => ({
    goal_type: goal?.goal_type ?? preset?.goal_type ?? 'savings_target',
    name: goal?.name ?? preset?.name ?? '',
    target_amount: str(goal?.target_amount ?? preset?.target_amount),
    current_amount: editing ? str(goal.current_amount) : '',
    target_percent: str(goal?.target_percent ?? preset?.target_percent),
    category: goal?.category ?? preset?.category ?? '',
    target_date: goal?.target_date ?? '',
    status: goal?.status ?? 'active',
  }))
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const type = form.goal_type

  function payload() {
    const p = { name: form.name.trim() }
    if (type === 'spending_reduction') {
      p.category = form.category
      p.target_percent = form.target_percent
    } else {
      p.target_amount = form.target_amount
    }
    if (type === 'savings_target') {
      if (form.current_amount !== '') p.current_amount = form.current_amount
      p.target_date = form.target_date || null
    }
    return p
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateGoal({ ...form, isNew: !editing })
    setErrors(next)
    if (Object.keys(next).length) return
    setSaving(true)
    setServerError('')
    try {
      let result
      if (editing) {
        const all = { ...payload(), status: form.status }
        const changes = Object.fromEntries(Object.entries(all).filter(([k, v]) => !same(v, goal[k])))
        if (!Object.keys(changes).length) return onClose()
        result = await updateGoal(goal.id, changes)
      } else {
        const p = payload()
        if (p.target_date === null) delete p.target_date
        result = await createGoal({ goal_type: type, ...p })
      }
      onSaved(result)
    } catch (err) {
      setErrors(getFieldErrors(err))
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  const typeInfo = GOAL_TYPES.find((t) => t.value === type)

  return (
    <Modal title={editing ? 'Edit goal' : 'New goal'} onClose={onClose} dismissible={!saving}>
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {serverError && (
          <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">{serverError}</div>
        )}

        {!editing && (
          <fieldset>
            <legend className="field-label">What kind of goal?</legend>
            <div className="grid gap-2 sm:grid-cols-3">
              {GOAL_TYPES.map((t) => (
                <label
                  key={t.value}
                  className={`cursor-pointer rounded-2xl border p-3 text-sm transition-colors ${
                    type === t.value ? 'border-brand neu-inset-sm' : 'border-transparent neu-sm hover:border-ink/30'
                  }`}
                >
                  <input type="radio" name="goal_type" value={t.value} checked={type === t.value}
                    onChange={update('goal_type')} className="sr-only" />
                  <span className="block font-semibold text-ink">{t.label}</span>
                  <span className="mt-1 block text-xs text-body">{t.example}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <p className="rounded-2xl neu-inset-sm px-4 py-3 text-xs text-body">{typeInfo.help}</p>

        <FormField label="Goal name" placeholder={typeInfo.example} maxLength={100} value={form.name}
          onChange={update('name')} error={errors.name} />

        {type === 'spending_reduction' ? (
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField as="select" label="Category" value={form.category} onChange={update('category')} error={errors.category}>
              <option value="">Choose…</option>
              {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </FormField>
            <FormField label="Reduce by (%)" inputMode="decimal" placeholder="20" value={form.target_percent}
              onChange={update('target_percent')} error={errors.target_percent} />
          </div>
        ) : (
          <FormField label={type === 'monthly_savings' ? 'Save each month (Rs.)' : 'Target amount (Rs.)'}
            inputMode="decimal" placeholder={type === 'monthly_savings' ? '10000' : '50000'} value={form.target_amount}
            onChange={update('target_amount')} error={errors.target_amount} />
        )}

        {type === 'savings_target' && (
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Already saved (Rs.)" inputMode="decimal" placeholder="0" value={form.current_amount}
              onChange={update('current_amount')} error={errors.current_amount} />
            <FormField label="Target date (optional)" type="date" min={todayISO()} value={form.target_date}
              onChange={update('target_date')} error={errors.target_date} />
          </div>
        )}

        {editing && (
          <FormField as="select" label="Status" value={form.status} onChange={update('status')} error={errors.status}>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </FormField>
        )}

        <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : editing ? 'Save changes' : 'Create goal'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
