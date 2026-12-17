/**
 * The mark: a "P" whose bowl is a coin (the ring) with the rupee being tracked at its centre (the dot).
 * It uses the palette, so it follows the realtime colours. public/favicon.svg is the same drawing.
 */
export function LogoMark({ className = 'h-10 w-10' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="10" className="fill-brand" />
      <path d="M10.75 13.75V24.5" fill="none" className="stroke-on-brand" strokeWidth="3.2" strokeLinecap="round" />
      <circle cx="17" cy="13.75" r="6.25" fill="none" className="stroke-on-brand" strokeWidth="3.2" />
      <circle cx="17" cy="13.75" r="2.1" className="fill-accent" />
    </svg>
  )
}

export default function Logo() {
  return (
    <div className="flex items-center gap-3">
      <span className="rounded-xl neu-sm"><LogoMark /></span>
      <span className="font-display text-xl font-extrabold tracking-tight text-ink">
        Paisa<span className="text-brand">Pal</span>
      </span>
    </div>
  )
}
