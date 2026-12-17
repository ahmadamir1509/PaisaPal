import { beforeEach, describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import PaletteDock, { PaletteButton } from '../components/PaletteDock.jsx'
import {
  contrast, DEFAULT_PALETTE, getPalette, isDark, PRESETS, randomPalette, readableOn, setDockOpen, setPalette, toggleMode,
} from '../utils/theme.js'

const cssVar = (name) => document.documentElement.style.getPropertyValue(name)

beforeEach(() => {
  setPalette(DEFAULT_PALETTE)
  setDockOpen(false)
})

describe('palette maths', () => {
  it('matches known WCAG contrast values', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 2)
    expect(readableOn('#ffe066')).toBe('#000000')
  })

  it('ships presets with readable text and buttons', () => {
    PRESETS.forEach(({ colors }) => {
      expect(contrast(colors.text, colors.background)).toBeGreaterThan(10)
      expect(contrast(colors.primary, colors.background)).toBeGreaterThan(4.5)
      expect(contrast(colors.primary, readableOn(colors.primary))).toBeGreaterThan(4.5)
    })
  })

  it('random palettes are always readable, in light and dark', () => {
    for (let i = 0; i < 200; i++) {
      const dark = i % 2 === 0
      const p = randomPalette(dark)
      expect(isDark(p)).toBe(dark)
      expect(contrast(p.text, p.background)).toBeGreaterThanOrEqual(10)
      expect(contrast(p.primary, p.background)).toBeGreaterThanOrEqual(4.5)
      expect(isDark(toggleMode(p))).toBe(!dark)
    }
  })
})

describe('PaletteDock', () => {
  it('repaints the page and remembers the colour as soon as it changes', () => {
    render(<><PaletteButton /><PaletteDock /></>)
    fireEvent.click(screen.getByRole('button', { name: 'Colours' }))
    fireEvent.change(screen.getByLabelText('Primary'), { target: { value: '#ffe066' } })
    expect(cssVar('--rt-primary')).toBe('#ffe066')
    expect(cssVar('--rt-on-primary')).toBe('#000000')
    expect(JSON.parse(localStorage.getItem('paisapal.palette')).primary).toBe('#ffe066')
  })

  it('switches to dark, warns about unreadable text, and resets', () => {
    setDockOpen(true)
    render(<PaletteDock />)
    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark' }))
    expect(document.documentElement.dataset.mode).toBe('dark')
    fireEvent.change(screen.getByLabelText('Text'), { target: { value: getPalette().background } })
    expect(screen.getByRole('status')).toHaveTextContent('Text is hard to read (1.0:1)')
    fireEvent.click(screen.getByRole('button', { name: 'Reset colours' }))
    expect(getPalette()).toEqual(DEFAULT_PALETTE)
    expect(document.documentElement.dataset.mode).toBe('light')
  })
})
