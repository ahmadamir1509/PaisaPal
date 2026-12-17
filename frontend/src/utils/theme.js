// Realtime colours: the whole UI is painted from FIVE role colours (text, background, primary,
// secondary, accent). They are written to CSS variables on <html>; index.css derives every tint and
// neumorphic shadow from them with color-mix(), so a change shows everywhere at once, with no reload.
import { useSyncExternalStore } from 'react'

const STORAGE_KEY = 'paisapal.palette' // colours only; nothing personal is stored here
export const MIN_CONTRAST = 4.5 // WCAG AA for normal text

export const ROLES = [
  { key: 'text', label: 'Text' },
  { key: 'background', label: 'Background' },
  { key: 'primary', label: 'Primary' },
  { key: 'secondary', label: 'Secondary' },
  { key: 'accent', label: 'Accent' },
]

// Backgrounds stay off pure white/black: neumorphism needs room for a lighter AND a darker shadow.
export const PRESETS = [
  { name: 'Mint', colors: { text: '#14231f', background: '#e3eae8', primary: '#0b7158', secondary: '#a9d6c7', accent: '#e0713a' } },
  { name: 'Lagoon', colors: { text: '#12202e', background: '#e2e8ef', primary: '#1c5fa8', secondary: '#abcbe8', accent: '#d9583b' } },
  { name: 'Plum', colors: { text: '#291a2c', background: '#ece5ec', primary: '#843a86', secondary: '#dcb6d8', accent: '#2f8f83' } },
  { name: 'Graphite', colors: { text: '#e6ebee', background: '#262b30', primary: '#62d0a6', secondary: '#35594f', accent: '#f0935f' } },
]
export const DEFAULT_PALETTE = PRESETS[0].colors

/* ---------- colour maths ---------- */
const isHex = (v) => typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v)
const toRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)

function luminance(hex) {
  const [r, g, b] = toRgb(hex).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

export const isDark = (palette) => luminance(palette.background) < 0.18

/** Black or white, whichever reads better on the given colour (always at least 4.5:1). */
export const readableOn = (hex) => (contrast(hex, '#ffffff') >= contrast(hex, '#000000') ? '#ffffff' : '#000000')

function toHsl(hex) {
  const [r, g, b] = toRgb(hex)
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  const d = max - min
  if (!d) return [0, 0, l]
  const s = d / (1 - Math.abs(2 * l - 1))
  const h = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4
  return [h * 60, s, l]
}

function fromHsl(h, s, l) {
  const a = s * Math.min(l, 1 - l)
  const channel = (n) => {
    const k = (n + (((h % 360) + 360) % 360) / 30) % 12
    return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0')
  }
  return `#${channel(0)}${channel(8)}${channel(4)}`
}

/** Moves lightness away from the background until the colour is clearly visible on it. */
function ensureContrast(h, s, l, background, min) {
  const step = luminance(background) < 0.18 ? 0.02 : -0.02
  let color = fromHsl(h, s, l)
  for (let i = 0; i < 40 && contrast(color, background) < min; i++) {
    l = Math.max(0, Math.min(1, l + step))
    color = fromHsl(h, s, l)
  }
  return color
}

/** Same hues, other lightness: turns a light palette dark and back. */
export function toggleMode(palette) {
  const dark = !isDark(palette)
  const [h, s] = toHsl(palette.background)
  const background = fromHsl(h, Math.min(s, dark ? 0.14 : 0.2), dark ? 0.17 : 0.905)
  const shift = (hex, l, min) => {
    const [hh, ss] = toHsl(hex)
    return ensureContrast(hh, ss, l, background, min)
  }
  return {
    text: shift(palette.text, dark ? 0.92 : 0.11, 10),
    background,
    primary: shift(palette.primary, dark ? 0.6 : 0.36, 4.5),
    secondary: shift(palette.secondary, dark ? 0.3 : 0.76, 1),
    accent: shift(palette.accent, dark ? 0.64 : 0.52, 3),
  }
}

/** A random but always readable palette; keeps the current light/dark mode. */
export function randomPalette(dark = false, random = Math.random) {
  const hue = random() * 360
  const background = fromHsl(hue, 0.1 + random() * 0.14, dark ? 0.17 : 0.905)
  const primaryHue = hue + (random() - 0.5) * 60
  const accentHue = primaryHue + 130 + random() * 100
  return {
    text: ensureContrast(hue, 0.25, dark ? 0.92 : 0.11, background, 10),
    background,
    primary: ensureContrast(primaryHue, 0.5 + random() * 0.3, dark ? 0.62 : 0.38, background, 4.5),
    secondary: fromHsl(primaryHue + 20, 0.35 + random() * 0.2, dark ? 0.3 : 0.76),
    accent: ensureContrast(accentHue, 0.6 + random() * 0.2, dark ? 0.64 : 0.52, background, 3),
  }
}

/* ---------- store ---------- */
const isPalette = (p) => Boolean(p) && ROLES.every((r) => isHex(p[r.key]))

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY))
    if (isPalette(saved)) return saved
  } catch {
    // unreadable or blocked storage: use the default colours
  }
  return DEFAULT_PALETTE
}

let state = { palette: load(), open: false }
const listeners = new Set()
const emit = () => listeners.forEach((l) => l())
const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function applyPalette(palette, root = document.documentElement) {
  ROLES.forEach((r) => root.style.setProperty(`--rt-${r.key}`, palette[r.key]))
  root.style.setProperty('--rt-on-primary', readableOn(palette.primary))
  root.dataset.mode = isDark(palette) ? 'dark' : 'light'
}

export function setPalette(palette) {
  if (!isPalette(palette)) return
  state = { ...state, palette }
  applyPalette(palette)
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(palette))
  } catch {
    // private mode: the colours still apply until the page is reloaded
  }
  emit()
}

export function setDockOpen(open) {
  state = { ...state, open }
  emit()
}

export const getPalette = () => state.palette
export const useTheme = () => useSyncExternalStore(subscribe, () => state)
