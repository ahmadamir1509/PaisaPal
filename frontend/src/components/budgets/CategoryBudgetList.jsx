import Icon from '../Icon.jsx'
import BudgetProgress, { LevelBadge } from './BudgetProgress.jsx'
import { formatPKR } from '../../utils/format.js'
import { LEVEL_STYLES } from '../../utils/constants.js'

function Row({ item, onEdit, onDelete }) {
  const over = item.remaining < 0
  const style = LEVEL_STYLES[item.level]
  return (
    <li className="py-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold text-ink">{item.category}</p>
            <LevelBadge level={item.level} />
          </div>
          <p className="mt-0.5 text-sm text-body tabular-nums">
            {formatPKR(item.spent)} of {formatPKR(item.amount)}
            <span className="text-mute"> · {item.transactions} txn</span>
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <span className={`mr-2 text-sm font-semibold tabular-nums ${style.text}`}>
            {item.utilization == null ? '—' : `${item.utilization}%`}
          </span>
          <button type="button" className="btn-ghost" onClick={() => onEdit(item)} aria-label={`Edit ${item.category} budget`}>
            <Icon name="pencil" className="h-4 w-4" />
          </button>
          <button
            type="button"
            className="btn-ghost hover:bg-negative-pale hover:text-negative-deep"
            onClick={() => onDelete(item)}
            aria-label={`Delete ${item.category} budget`}
          >
            <Icon name="trash" className="h-4 w-4" />
          </button>
        </div>
      </div>
      <div className="mt-3">
        <BudgetProgress utilization={item.utilization} level={item.level} thresholds={item.alert_thresholds} label={`${item.category} budget used`} />
      </div>
      <p className={`mt-2 text-xs ${over ? 'font-semibold text-negative-deep' : 'text-body'}`}>
        {over ? `Over by ${formatPKR(-item.remaining)}` : `${formatPKR(item.remaining)} left`}
      </p>
    </li>
  )
}

export default function CategoryBudgetList({ items, unbudgeted, onAdd, onEdit, onDelete, onSetFor }) {
  return (
    <section className="card" aria-labelledby="category-budgets-title">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="eyebrow">By category</p>
          <h2 id="category-budgets-title" className="mt-1 text-xl font-semibold text-ink">
            Category budgets
          </h2>
        </div>
        <button type="button" className="btn-secondary" onClick={onAdd}>
          <Icon name="plus" className="h-4 w-4" /> Add
        </button>
      </div>

      {items.length === 0 ? (
        <p className="mt-6 rounded-2xl neu-inset-sm p-5 text-sm text-body">
          No category limits yet. Add one for categories you want to watch closely, like Groceries or Shopping.
        </p>
      ) : (
        <ul className="mt-2 divide-y divide-sage">
          {items.map((item) => (
            <Row key={item.category} item={item} onEdit={onEdit} onDelete={onDelete} />
          ))}
        </ul>
      )}

      {unbudgeted.length > 0 && (
        <div className="mt-6 border-t border-sage pt-5">
          <p className="eyebrow">Spending without a budget</p>
          <ul className="mt-3 space-y-2">
            {unbudgeted.map((u) => (
              <li key={u.category} className="flex items-center justify-between gap-3 rounded-2xl neu-inset-sm px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-ink">{u.category}</p>
                  <p className="text-xs text-body tabular-nums">
                    {formatPKR(u.spent)} · {u.transactions} txn
                  </p>
                </div>
                <button type="button" className="btn-ghost neu-sm" onClick={() => onSetFor(u.category)}>
                  Set budget
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
