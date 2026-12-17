import Icon from '../Icon.jsx'
import { formatDate, formatPKR } from '../../utils/format.js'

function Amount({ expense }) {
  const income = expense.transaction_type === 'income'
  return (
    <span className={`font-semibold tabular-nums ${income ? 'text-positive-deep' : 'text-ink'}`}>
      {income ? '+ ' : ''}
      {formatPKR(expense.amount)}
    </span>
  )
}

function Actions({ expense, onEdit, onDelete, busy }) {
  return (
    <div className="flex justify-end gap-1">
      <button type="button" className="btn-ghost" onClick={() => onEdit(expense)} aria-label={`Edit expense ${expense.id}`}>
        <Icon name="pencil" className="h-4 w-4" />
      </button>
      <button
        type="button"
        className="btn-ghost hover:bg-negative-pale hover:text-negative-deep"
        onClick={() => onDelete(expense)}
        disabled={busy}
        aria-label={`Delete expense ${expense.id}`}
      >
        <Icon name="trash" className="h-4 w-4" />
      </button>
    </div>
  )
}

export function CategoryBadge({ category }) {
  return <span className="badge bg-sage text-ink">{category}</span>
}

export default function ExpenseTable({ items, onEdit, onDelete, busyId }) {
  return (
    <>
      {/* Desktop table */}
      <table className="hidden w-full text-sm md:table">
        <thead>
          <tr className="bg-sage text-left">
            <th scope="col" className="eyebrow rounded-l-xl px-4 py-3 text-body">Date</th>
            <th scope="col" className="eyebrow px-4 py-3 text-body">Description</th>
            <th scope="col" className="eyebrow px-4 py-3 text-body">Category</th>
            <th scope="col" className="eyebrow px-4 py-3 text-right text-body">Amount</th>
            <th scope="col" className="rounded-r-xl px-4 py-3"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {items.map((e) => (
            <tr key={e.id} className="border-b border-sage last:border-0 hover:bg-sage/40">
              <td className="whitespace-nowrap px-4 py-3 text-body">{formatDate(e.transaction_date)}</td>
              <td className="max-w-xs px-4 py-3">
                <p className="truncate text-ink" title={e.description}>
                  {e.description || <span className="text-mute">No description</span>}
                </p>
                {e.source !== 'manual' && <p className="text-xs text-mute">via {e.source}</p>}
              </td>
              <td className="px-4 py-3"><CategoryBadge category={e.category} /></td>
              <td className="whitespace-nowrap px-4 py-3 text-right"><Amount expense={e} /></td>
              <td className="px-2 py-2"><Actions expense={e} onEdit={onEdit} onDelete={onDelete} busy={busyId === e.id} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* Mobile list */}
      <ul className="divide-y divide-sage md:hidden">
        {items.map((e) => (
          <li key={e.id} className="flex items-center gap-3 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-ink">{e.description || e.category}</p>
              <p className="text-xs text-body">
                {formatDate(e.transaction_date)} · {e.category}
              </p>
            </div>
            <Amount expense={e} />
            <Actions expense={e} onEdit={onEdit} onDelete={onDelete} busy={busyId === e.id} />
          </li>
        ))}
      </ul>
    </>
  )
}
