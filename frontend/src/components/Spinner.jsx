export default function Spinner({ label = 'Loading…', className = '' }) {
  return (
    <div className={`flex items-center gap-3 text-sm text-body ${className}`} role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-sage-strong border-t-ink" aria-hidden="true" />
      {label}
    </div>
  )
}
