import { useEffect, useRef } from 'react'
import Icon from './Icon.jsx'
import {
  contrast, DEFAULT_PALETTE, isDark, MIN_CONTRAST, PRESETS, randomPalette, ROLES, setDockOpen, setPalette, toggleMode, useTheme,
} from '../utils/theme.js'

/** Opens/closes the colour dock. */
export function PaletteButton({ className = '', label = true }) {
  const { open } = useTheme()
  return (
    <button type="button" className={`btn-ghost neu-sm ${className}`} aria-expanded={open} onClick={() => setDockOpen(!open)}
      aria-label={label ? undefined : 'Colours'}>
      <Icon name="palette" className="h-4 w-4" />
      {label && 'Colours'}
    </button>
  )
}

/** Live colour editor. It is not a dialog: the page stays visible and usable, so every change can be seen at once. */
export default function PaletteDock() {
  const { palette, open } = useTheme()
  const panel = useRef(null)

  useEffect(() => {
    if (open) panel.current?.querySelector('input')?.focus({ preventScroll: true })
  }, [open])

  if (!open) return null
  const dark = isDark(palette)
  const ratio = contrast(palette.text, palette.background)
  return (
    <section ref={panel} data-palette-dock aria-label="Realtime colours"
      onKeyDown={(e) => e.key === 'Escape' && setDockOpen(false)}
      className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-3xl rounded-card bg-canvas p-4 neu-float">
      <div className="flex flex-wrap items-end justify-center gap-x-5 gap-y-4 sm:justify-between">
        <div className="flex gap-2 sm:gap-3">
          {ROLES.map((r) => (
            <label key={r.key} className="flex w-14 cursor-pointer flex-col items-center gap-1.5 text-[11px] font-semibold text-body sm:w-[4.5rem] sm:text-xs">
              <input type="color" className="swatch" value={palette[r.key]}
                onChange={(e) => setPalette({ ...palette, [r.key]: e.target.value })} />
              {r.label}
            </label>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <button type="button" className="btn-primary px-4 py-2 text-sm" onClick={() => setPalette(randomPalette(dark))}>
            <Icon name="shuffle" className="h-4 w-4" /> Randomise
          </button>
          <button type="button" className="btn-ghost neu-sm p-2.5" onClick={() => setPalette(toggleMode(palette))}
            aria-label={dark ? 'Switch to light' : 'Switch to dark'} title={dark ? 'Switch to light' : 'Switch to dark'}>
            <Icon name={dark ? 'sun' : 'moon'} className="h-4 w-4" />
          </button>
          <button type="button" className="btn-ghost neu-sm p-2.5" onClick={() => setPalette(DEFAULT_PALETTE)} aria-label="Reset colours" title="Reset colours">
            <Icon name="refresh" className="h-4 w-4" />
          </button>
          <button type="button" className="btn-ghost p-2.5" onClick={() => setDockOpen(false)} aria-label="Close colours" title="Close">
            <Icon name="close" className="h-4 w-4" />
          </button>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
        {PRESETS.map((p) => {
          const active = ROLES.every((r) => p.colors[r.key] === palette[r.key])
          return (
            <button key={p.name} type="button" aria-pressed={active} onClick={() => setPalette(p.colors)}
              className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold text-ink ${active ? 'neu-inset-sm' : 'neu-sm'}`}>
              <span className="flex -space-x-1" aria-hidden="true">
                {['background', 'primary', 'accent'].map((k) => (
                  <span key={k} className="h-3 w-3 rounded-full ring-1 ring-ink/20" style={{ background: p.colors[k] }} />
                ))}
              </span>
              {p.name}
            </button>
          )
        })}
        <p className={`text-xs sm:ml-auto ${ratio < MIN_CONTRAST ? 'font-semibold text-negative-deep' : 'text-mute'}`} role="status">
          {ratio < MIN_CONTRAST
            ? `Text is hard to read (${ratio.toFixed(1)}:1). Aim for ${MIN_CONTRAST}:1 or more.`
            : `Text contrast ${ratio.toFixed(1)}:1`}
        </p>
      </div>
    </section>
  )
}
