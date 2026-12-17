import { useId, useState } from 'react'

/**
 * A titled card with a Chart / Table switch, so every chart can also be read as a table
 * (screen readers, colour-blind users, exact numbers). `empty` shows an honest empty state.
 */
export default function ChartCard({ title, subtitle, columns, rows, empty, emptyText = 'No data for this period yet.', children, className = '' }) {
  const [table, setTable] = useState(false)
  const id = useId()
  return (
    <section className={`card ${className}`} aria-labelledby={id}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id={id} className="font-display text-lg font-bold text-ink">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-body">{subtitle}</p>}
        </div>
        {!empty && columns && (
          <button type="button" className="press rounded-full px-3 py-1 text-xs font-semibold text-body hover:text-ink" onClick={() => setTable((t) => !t)}
            aria-pressed={table}>
            {table ? 'Chart' : 'Table'}
          </button>
        )}
      </div>
      <div className="mt-4">
        {empty ? (
          <p className="flex h-40 items-center justify-center rounded-2xl neu-inset-sm text-sm text-body">{emptyText}</p>
        ) : table ? (
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-mute">
                  {columns.map((c) => <th key={c.key} className={`pb-2 font-semibold ${c.right ? 'text-right' : ''}`}>{c.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className="border-t border-sage">
                    {columns.map((c) => (
                      <td key={c.key} className={`py-1.5 text-ink ${c.right ? 'text-right tabular-nums' : ''}`}>
                        {c.format ? c.format(r[c.key], r) : r[c.key]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </div>
    </section>
  )
}
