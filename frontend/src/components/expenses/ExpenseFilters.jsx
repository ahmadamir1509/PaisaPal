import Icon from '../Icon.jsx'
import { CATEGORIES, EMPTY_FILTERS } from '../../utils/constants.js'
import { todayISO } from '../../utils/format.js'

function Filter({ label, children }) {
  return (
    <label className="block min-w-0">
      <span className="mb-1 block text-xs font-semibold text-body">{label}</span>
      {children}
    </label>
  )
}

export default function ExpenseFilters({ filters, onChange }) {
  const set = (field) => (e) => onChange({ ...filters, [field]: e.target.value })
  const active = Object.entries(filters).some(([k, v]) => v !== EMPTY_FILTERS[k])

  return (
    <div className="space-y-3">
      {/* Row 1: search, sort, clear */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <Filter label="Search">
            <span className="relative block">
              <Icon name="search" className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-mute" />
              <input
                className="input pl-10"
                placeholder="Description or category…"
                value={filters.search}
                onChange={set('search')}
                maxLength={100}
              />
            </span>
          </Filter>
        </div>
        <div className="sm:w-48">
          <Filter label="Sort by">
            <select className="input" value={filters.sort} onChange={set('sort')}>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="amount_desc">Highest amount</option>
              <option value="amount_asc">Lowest amount</option>
            </select>
          </Filter>
        </div>
      </div>

      {/* Row 2: category, type, date range */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Filter label="Category">
          <select className="input" value={filters.category} onChange={set('category')}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </Filter>
        <Filter label="Type">
          <select className="input" value={filters.transaction_type} onChange={set('transaction_type')}>
            <option value="">All types</option>
            <option value="expense">Expenses</option>
            <option value="income">Income</option>
          </select>
        </Filter>
        <Filter label="From">
          <input type="date" className="input" value={filters.date_from} max={filters.date_to || todayISO()} onChange={set('date_from')} />
        </Filter>
        <Filter label="To">
          <input
            type="date"
            className="input"
            value={filters.date_to}
            min={filters.date_from || undefined}
            max={todayISO()}
            onChange={set('date_to')}
          />
        </Filter>
      </div>

      {active && (
        <button type="button" className="btn-ghost -ml-3" onClick={() => onChange(EMPTY_FILTERS)}>
          <Icon name="close" className="h-4 w-4" /> Clear filters
        </button>
      )}
    </div>
  )
}
