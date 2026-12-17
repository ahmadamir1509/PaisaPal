import Icon from './Icon.jsx'

export default function Notice({ notice, onDismiss }) {
  if (!notice) return null
  const tone = notice.tone === 'negative' ? 'bg-negative-pale text-negative-deep' : 'bg-positive-pale text-positive-deep'
  return (
    <div className={`mb-6 flex items-start justify-between gap-4 rounded-2xl p-4 text-sm ${tone}`} role="status">
      <span>{notice.message}</span>
      <button type="button" onClick={onDismiss} aria-label="Dismiss">
        <Icon name="close" className="h-4 w-4" />
      </button>
    </div>
  )
}
