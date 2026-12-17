import { useEffect, useId, useRef } from 'react'
import Icon from './Icon.jsx'

/** Accessible dialog: Escape closes, focus moves inside, background is dimmed. */
export default function Modal({ title, description, onClose, children, size = 'md', dismissible = true }) {
  const titleId = useId()
  const panelRef = useRef(null)

  useEffect(() => {
    const previous = document.activeElement
    const first = panelRef.current?.querySelector('input, select, textarea, button:not([data-close])')
    first?.focus()
    const onKey = (e) => e.key === 'Escape' && dismissible && onClose()
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      previous?.focus?.()
    }
  }, [onClose, dismissible])

  const width = size === 'sm' ? 'max-w-md' : 'max-w-lg'
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center p-4 sm:items-center">
      <div className="absolute inset-0 bg-black/45" onClick={dismissible ? onClose : undefined} aria-hidden="true" />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`relative w-full ${width} max-h-[90vh] overflow-y-auto rounded-card bg-canvas p-6 neu-float sm:p-8`}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold text-ink">
              {title}
            </h2>
            {description && <p className="mt-1 text-sm text-body">{description}</p>}
          </div>
          {dismissible && (
            <button type="button" data-close className="-m-2 rounded-full p-2 hover:bg-sage" onClick={onClose} aria-label="Close">
              <Icon name="close" />
            </button>
          )}
        </div>
        <div className="mt-6">{children}</div>
      </div>
    </div>
  )
}
