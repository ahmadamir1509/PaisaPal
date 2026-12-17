import { useCallback, useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import ExpenseFormModal from '../components/expenses/ExpenseFormModal.jsx'
import ExpenseFilters from '../components/expenses/ExpenseFilters.jsx'
import { EMPTY_FILTERS } from '../utils/constants.js'
import ExpenseTable from '../components/expenses/ExpenseTable.jsx'
import TotalsPanel from '../components/expenses/TotalsPanel.jsx'
import useDebouncedValue from '../hooks/useDebouncedValue.js'
import { listExpenses, requestDeleteExpense } from '../services/expenseService.js'
import { getErrorMessage } from '../services/api.js'
import { formatPKR } from '../utils/format.js'

const PAGE_SIZE = 20

function Stat({ label, value, tone = 'ink' }) {
  const color = tone === 'positive' ? 'text-positive-deep' : 'text-ink'
  return (
    <div className="card">
      <p className="eyebrow">{label}</p>
      <p className={`mt-2 text-2xl font-semibold tabular-nums ${color}`}>{value}</p>
    </div>
  )
}

export default function Expenses() {
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [page, setPage] = useState(0)
  const [result, setResult] = useState({ loading: true, data: null, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [editing, setEditing] = useState(null) // null | 'new' | expense
  const [approval, setApproval] = useState(null)
  const [busyId, setBusyId] = useState(null)
  const [notice, setNotice] = useState(null)

  const debouncedSearch = useDebouncedValue(filters.search)
  const query = { ...filters, search: debouncedSearch, limit: PAGE_SIZE, offset: page * PAGE_SIZE }
  const queryKey = JSON.stringify(query)

  useEffect(() => {
    let active = true
    listExpenses(JSON.parse(queryKey))
      .then((data) => active && setResult({ loading: false, data, error: '' }))
      .catch((err) => active && setResult({ loading: false, data: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [queryKey, reloadKey])

  // Auto-hide the success banner
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 5000)
    return () => clearTimeout(t)
  }, [notice])

  const reload = useCallback((message, tone = 'positive') => {
    if (message) setNotice({ message, tone })
    setResult((r) => ({ ...r, loading: true }))
    setReloadKey((k) => k + 1)
  }, [])

  function changeFilters(next) {
    setFilters(next)
    setPage(0)
    setResult((r) => ({ ...r, loading: true }))
  }

  async function startDelete(expense) {
    setBusyId(expense.id)
    try {
      const res = await requestDeleteExpense(expense.id) // creates a pending approval only
      setApproval(res.approval)
    } catch (err) {
      setNotice({ message: getErrorMessage(err), tone: 'negative' })
    } finally {
      setBusyId(null)
    }
  }

  const data = result.data
  const total = data?.total_count ?? 0
  const filtered = Object.entries(filters).some(([k, v]) => v !== EMPTY_FILTERS[k])
  const firstRow = total === 0 ? 0 : page * PAGE_SIZE + 1
  const lastRow = Math.min((page + 1) * PAGE_SIZE, total)

  return (
    <>
      <PageHeader
        eyebrow="Money out"
        title="Expenses"
        description="Every transaction you have recorded. Search, filter, correct or remove them."
        actions={
          <button type="button" className="btn-primary" onClick={() => setEditing('new')}>
            <Icon name="plus" className="h-5 w-5" />
            Add expense
          </button>
        }
      />

      <Notice notice={notice} onDismiss={() => setNotice(null)} />

      <div className="grid gap-6 sm:grid-cols-3">
        <Stat label={filtered ? 'Spent (filtered)' : 'Total spent'} value={data ? formatPKR(data.total_expenses) : '—'} />
        <Stat label={filtered ? 'Income (filtered)' : 'Total income'} value={data ? formatPKR(data.total_income) : '—'} tone="positive" />
        <Stat label="Transactions" value={data ? total.toLocaleString() : '—'} />
      </div>

      <div className="mt-6">
        <TotalsPanel refreshKey={reloadKey} />
      </div>

      <section className="card mt-6" aria-label="Transactions">
        <ExpenseFilters filters={filters} onChange={changeFilters} />

        <div className="mt-6">
          {result.error ? (
            <div className="rounded-2xl bg-negative-pale p-6 text-center" role="alert">
              <p className="text-sm text-negative-deep">{result.error}</p>
              <button type="button" className="btn-outline mt-4" onClick={() => reload()}>
                Try again
              </button>
            </div>
          ) : !data ? (
            <Spinner className="justify-center py-16" label="Loading expenses…" />
          ) : data.items.length === 0 ? (
            <div className="flex flex-col items-center py-16 text-center">
              <span className="flex h-14 w-14 items-center justify-center rounded-full neu-inset-sm">
                <Icon name={filtered ? 'search' : 'receipt'} className="h-6 w-6" />
              </span>
              <h3 className="mt-4 text-lg font-semibold text-ink">{filtered ? 'No matching transactions' : 'No expenses yet'}</h3>
              <p className="mt-1 max-w-sm text-sm text-body">
                {filtered
                  ? 'Try a different search or clear the filters.'
                  : 'Add your first expense to start tracking where your money goes.'}
              </p>
              {filtered ? (
                <button type="button" className="btn-secondary mt-5" onClick={() => changeFilters(EMPTY_FILTERS)}>
                  Clear filters
                </button>
              ) : (
                <button type="button" className="btn-primary mt-5" onClick={() => setEditing('new')}>
                  <Icon name="plus" className="h-5 w-5" /> Add expense
                </button>
              )}
            </div>
          ) : (
            <div className={`transition-opacity ${result.loading ? 'opacity-50' : ''}`} aria-busy={result.loading}>
              <ExpenseTable items={data.items} onEdit={setEditing} onDelete={startDelete} busyId={busyId} />
              <div className="mt-4 flex items-center justify-between gap-4 text-sm text-body">
                <span>
                  Showing {firstRow}–{lastRow} of {total.toLocaleString()}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={page === 0}
                    onClick={() => {
                      setPage((p) => p - 1)
                      setResult((r) => ({ ...r, loading: true }))
                    }}
                  >
                    <Icon name="chevronLeft" className="h-4 w-4" /> Previous
                  </button>
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={lastRow >= total}
                    onClick={() => {
                      setPage((p) => p + 1)
                      setResult((r) => ({ ...r, loading: true }))
                    }}
                  >
                    Next <Icon name="chevronRight" className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </section>

      {editing && (
        <ExpenseFormModal
          expense={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(res) => {
            setEditing(null)
            reload(res.message)
          }}
        />
      )}

      {approval && (
        <ApprovalDialog
          approval={approval}
          confirmLabel="Delete expense"
          onCancel={() => {
            setApproval(null)
            setNotice({ message: 'Deletion cancelled. Nothing was changed.', tone: 'positive' })
          }}
          onDone={(res) => {
            setApproval(null)
            reload(res.message)
          }}
        />
      )}
    </>
  )
}
