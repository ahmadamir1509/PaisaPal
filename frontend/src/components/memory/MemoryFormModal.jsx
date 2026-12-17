import { useState } from 'react'
import Modal from '../Modal.jsx'
import FormField from '../FormField.jsx'
import { correctMemory, saveMemory } from '../../services/memoryService.js'
import { getErrorMessage } from '../../services/api.js'
import { validateMemory } from '../../utils/validation.js'

/**
 * Three uses:
 *   spec only        -> set a known fact for the first time (e.g. Monthly income)
 *   item (+ spec)    -> correct a stored fact (PUT)
 *   neither          -> add a custom note ("Favourite store": "Imtiaz")
 */
export default function MemoryFormModal({ spec, item, onClose, onSaved }) {
  const editing = Boolean(item)
  const custom = !spec && !editing
  const [label, setLabel] = useState('')
  const [value, setValue] = useState(item?.value ?? '')
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const title = editing ? `Correct “${item.label}”` : custom ? 'Add a note' : `Set ${spec.label.toLowerCase()}`
  const numeric = spec && (spec.value_type === 'amount' || spec.value_type === 'number')

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateMemory({ label, value }, spec)
    setErrors(next)
    if (Object.keys(next).length) return
    setSaving(true)
    try {
      const result = editing ? await correctMemory(item.id, value) : await saveMemory(custom ? label.trim() : spec.key, value)
      onSaved(result)
    } catch (err) {
      setErrors({ value: getErrorMessage(err) })
      setSaving(false)
    }
  }

  return (
    <Modal
      title={title}
      description={spec?.description ?? 'A short fact you want the assistant to remember. Do not add passwords or account numbers.'}
      onClose={onClose}
      size="sm"
      dismissible={!saving}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {custom && (
          <FormField label="What is it?" placeholder="e.g. Favourite grocery store" maxLength={60} value={label}
            onChange={(e) => setLabel(e.target.value)} error={errors.label} />
        )}
        {spec?.choices ? (
          <FormField as="select" label={spec.label} value={value} onChange={(e) => setValue(e.target.value)} error={errors.value}>
            <option value="">Choose…</option>
            {spec.choices.map((c) => <option key={c} value={c}>{c[0].toUpperCase() + c.slice(1)}</option>)}
          </FormField>
        ) : (
          <FormField
            label={custom ? 'Value' : spec?.value_type === 'amount' ? `${spec.label} (Rs.)` : (spec?.label ?? item.label)}
            placeholder={spec ? `e.g. ${spec.example}` : 'e.g. Imtiaz, Saddar'}
            inputMode={numeric ? 'decimal' : undefined}
            maxLength={200}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            error={errors.value}
          />
        )}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving…' : editing ? 'Save correction' : 'Remember'}</button>
        </div>
      </form>
    </Modal>
  )
}
