import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import PageHeader from '../components/PageHeader.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import UserActions from '../components/admin/UserActions.jsx'
import useNotice from '../hooks/useNotice.js'
import { getUserRecords } from '../services/adminService.js'
import { getErrorMessage } from '../services/api.js'
import { formatDate, formatPKR, formatWhen } from '../utils/format.js'

const words = (key) => key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())

/** One kind of record as a table. `columns`: [label, render(row), alignRight?] */
function Records({ title, rows, columns, empty, className = '' }) {
  return (
    <section className={`card ${className}`} aria-label={title}>
      <h2 className="font-display text-lg font-bold text-ink">{title} <span className="text-sm font-semibold text-mute">{rows.length}</span></h2>
      {rows.length === 0 ? <p className="mt-2 text-sm text-body">{empty}</p> : (
        <div className="mt-4 max-h-96 overflow-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-mute">
                {columns.map(([label, , right]) => <th key={label} className={`pb-2 pr-4 font-semibold last:pr-0 ${right ? 'text-right' : ''}`}>{label}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-sage-strong">
                  {columns.map(([label, render, right]) => (
                    <td key={label} className={`py-2 pr-4 text-ink last:pr-0 ${right ? 'whitespace-nowrap text-right tabular-nums' : ''}`}>{render(r)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

const goalTarget = (g) => (g.goal_type === 'spending_reduction' ? `${g.target_percent}% less ${g.category}` : formatPKR(g.target_amount))

/** Read-only view of everything one account has recorded. Opening it is logged by the backend. */
export default function AdminUser() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { notice, show, clear } = useNotice()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    getUserRecords(id).then(setData).catch((err) => setError(getErrorMessage(err)))
  }, [id])
  useEffect(load, [load])

  const back = <Link to="/admin" className="text-sm font-semibold text-body hover:text-ink">← All accounts</Link>
  if (error) return <>{back}<p className="card mt-4 text-sm text-negative-deep" role="alert">{error}</p></>
  if (!data) return <div className="card"><Spinner className="justify-center py-16" label="Loading records…" /></div>

  const u = data.user
  return (
    <>
      <div className="mb-4">{back}</div>
      <PageHeader eyebrow={u.is_active ? 'Active account' : 'Disabled account'} title={u.full_name}
        description={`${u.email} · joined ${formatWhen(u.created_at)} · ${u.last_seen ? `last seen ${formatWhen(u.last_seen)}` : 'never logged in'}`}
        actions={<UserActions user={u} show={show} onChanged={(kind) => (kind === 'deleted' ? navigate('/admin', { replace: true }) : kind === 'status' && load())} />} />
      <Notice notice={notice} onDismiss={clear} />
      <div className="grid gap-6 xl:grid-cols-2">
        <Records className="xl:col-span-2" title="Latest transactions" rows={data.expenses} empty="No transactions recorded." columns={[
          ['Date', (r) => formatDate(r.transaction_date)], ['Description', (r) => r.description || '–'], ['Category', (r) => r.category],
          ['Amount', (r) => `${r.transaction_type === 'income' ? '+ ' : ''}${formatPKR(r.amount)}`, true]]} />
        <Records title="Budgets" rows={data.budgets} empty="No budgets set." columns={[
          ['Month', (r) => r.month], ['Category', (r) => r.category], ['Limit', (r) => formatPKR(r.amount), true]]} />
        <Records title="Goals" rows={data.goals} empty="No goals." columns={[
          ['Goal', (r) => r.name], ['Status', (r) => words(r.status)], ['Target', goalTarget, true]]} />
        <Records title="Recurring payments" rows={data.recurring} empty="No recurring payments." columns={[
          ['Name', (r) => r.name], ['Next due', (r) => (r.is_active ? formatDate(r.next_due_date) : 'Stopped')], ['Amount', (r) => formatPKR(r.amount), true]]} />
        <Records title="Remembered facts" rows={data.memory} empty="Nothing remembered." columns={[
          ['Fact', (r) => words(r.key)], ['Value', (r) => (r.value_type === 'amount' ? formatPKR(r.value) : r.value), true]]} />
      </div>
    </>
  )
}
