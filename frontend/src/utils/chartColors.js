// Chart colours, by the job they do (see the dataviz method):
// * Categorical (identity): fixed order, never cycled. Validated for colour-blind readers;
//   more than 8 categories fold into "Other".
// * Expenses are always blue (slot 1) and income always green (pair validated: CVD ΔE 27.2).
// * Status red is reserved for "over budget" and always comes with a text label.
// * The hex values live in index.css as --chart-*: one checked set for light surfaces, one for dark.
//   They do NOT follow the user's palette, so a category stays tellable apart with any colours.
export const CATEGORICAL = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `var(--chart-${n})`)
export const OTHER = 'var(--chart-other)'
export const EXPENSE = 'var(--chart-1)'
export const INCOME = 'var(--chart-6)'
export const BUDGET = 'var(--chart-budget)' // neutral reference bar (the limit), not a series identity
export const OVER = 'var(--chart-over)'
export const GRID = 'var(--color-sage-strong)'
export const AXIS = 'var(--color-mute)'
export const LABEL = 'var(--color-body)'
export const SURFACE = 'var(--color-canvas)'

/** Top 7 categories + "Other", each with a stable colour by rank of this list. */
export function foldCategories(items, max = 8) {
  if (items.length <= max) return items.map((c, i) => ({ ...c, color: CATEGORICAL[i] }))
  const head = items.slice(0, max - 1).map((c, i) => ({ ...c, color: CATEGORICAL[i] }))
  const rest = items.slice(max - 1)
  const total = rest.reduce((s, c) => s + c.total, 0)
  const share = Math.round(rest.reduce((s, c) => s + c.share, 0) * 10) / 10
  return [...head, { category: `Other (${rest.length})`, total, share, count: rest.reduce((s, c) => s + c.count, 0), color: OTHER }]
}

/** Short axis labels: 1500 -> 1.5k, 250000 -> 2.5L (lakh) */
export function shortRs(v) {
  if (v >= 100000) return `${+(v / 100000).toFixed(1)}L`
  if (v >= 1000) return `${+(v / 1000).toFixed(1)}k`
  return String(v)
}
