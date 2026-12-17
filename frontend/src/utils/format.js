const pkr = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 0, maximumFractionDigits: 2 })

/** 850.5 -> "Rs. 850.50", 12000 -> "Rs. 12,000" */
export function formatPKR(amount) {
  const value = Number(amount) || 0
  const hasPaisa = Math.round(value * 100) % 100 !== 0
  const text = hasPaisa
    ? value.toLocaleString('en-PK', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : pkr.format(value)
  return `Rs. ${text}`
}

/** Local date as YYYY-MM-DD (toISOString would use UTC and can be off by a day in Pakistan). */
export function todayISO(date = new Date()) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

/** "2026-12-17" -> "17 Dec 2026" */
export function formatDate(iso) {
  if (!iso) return ''
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** UTC timestamp -> local "17 Dec 2026, 7:46 pm" */
export function formatWhen(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true })
}

/** Unique key per form submission, used as the Idempotency-Key header. */
export function newRequestKey() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID()
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}

/** Current month as YYYY-MM (local time). */
export function currentMonth(date = new Date()) {
  return todayISO(date).slice(0, 7)
}

/** "2026-12" + 1 -> "2027-01" */
export function addMonths(month, delta) {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(y, m - 1 + delta, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** "2026-12" -> "December 2026" */
export function formatMonth(month) {
  const [y, m] = month.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })
}
