import { useId } from 'react'

/** Label + input/select + error message, wired together for screen readers. */
export default function FormField({ label, error, hint, as = 'input', children, ...props }) {
  const id = useId()
  const errorId = `${id}-error`
  const Control = as
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <Control
        id={id}
        className="input"
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={error ? errorId : undefined}
        {...props}
      >
        {children}
      </Control>
      {hint && !error && <p className="mt-1.5 text-xs text-mute">{hint}</p>}
      {error && (
        <p id={errorId} className="field-error">
          {error}
        </p>
      )}
    </div>
  )
}
