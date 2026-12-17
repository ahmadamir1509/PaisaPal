import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import UserActions from '../components/admin/UserActions.jsx'
import useDebouncedValue from '../hooks/useDebouncedValue.js'
import useNotice from '../hooks/useNotice.js'
import { getActivity, getOverview, getUsers } from '../services/adminService.js'
import { getErrorMessage } from '../services/api.js'
import { formatPKR, formatWhen } from '../utils/format.js'

const PAGE = 20
const ACTIONS = {
  viewed_records: 'opened the records of',
  enabled_user: 'enabled',
  disabled_user: 'disabled',
  deleted_user: 'deleted',
  // Only in older log lines: reset codes are now emailed to the user
  created_reset_code: 'created a reset code for',
  dismissed_reset: 'dismissed the reset request of',
}

function Tile({ label, value, note }) {
  return (
    <div className="card">
      <p className="eyebrow">{label}</p>
      <p className="mt-2 font-display text-2xl font-extrabold tabular-nums text-ink sm:text-3xl">{value}</p>
      {note && <p className="mt-1 text-sm text-body">{note}</p>}
    </div>
  )
}

/** Administrator home: totals, every account, and a log of what admins did. */
export default function Admin() {
  const { notice, show, clear } = useNotice()
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [state, setState] = useState({})
  const [version, setVersion] = useState(0)
  const term = useDebouncedValue(search)

  useEffect(() => {
    let active = true
    Promise.all([getOverview(), getUsers({ search: term, limit: PAGE, offset }), getActivity()])
      .then(([overview, users, activity]) => active && setState({ overview, users, activity }))
      .catch((err) => active && setState((s) => ({ ...s, error: getErrorMessage(err) })))
    return () => { active = false }
  }, [term, offset, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const { overview: o, users, activity, error } = state

  return (
    <>
      <PageHeader eyebrow="Administrator" title="Manage PaisaPal"
        description="Every account in one place. Records are read-only, and each time you open someone’s records it is logged." />
      <Notice notice={notice} onDismiss={clear} />
      {error && <p className="card mb-6 text-sm text-negative-deep" role="alert">{error}</p>}
      {!o ? (!error && <div className="card"><Spinner className="justify-center py-16" label="Loading accounts…" /></div>) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Tile label="Users" value={o.users} note={`${o.new_this_week} new this week`} />
            <Tile label="Active" value={o.active} note={`${o.disabled} disabled`} />
            <Tile label="Transactions" value={o.transactions} note="All accounts" />
            <Tile label="Total spending" value={formatPKR(o.total_spent)} note="All accounts" />
          </div>

          <section className="card mt-6" aria-labelledby="users-title">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <h2 id="users-title" className="font-display text-lg font-bold text-ink">Accounts</h2>
              <input type="search" className="input sm:max-w-xs" placeholder="Search name or email" aria-label="Search accounts" value={search}
                onChange={(e) => { setSearch(e.target.value); setOffset(0) }} />
            </div>
            {users.items.length === 0 ? (
              <p className="mt-6 text-sm text-body">No account matches “{term}”.</p>
            ) : (
              <ul className="mt-4 divide-y divide-sage-strong">
                {users.items.map((u) => (
                  <li key={u.id} className="flex flex-col gap-3 py-4 xl:flex-row xl:items-center xl:justify-between">
                    <div className="min-w-0 xl:w-80">
                      <p className="flex items-center gap-2 text-sm font-semibold text-ink">
                        <Link to={`/admin/users/${u.id}`} className="truncate underline-offset-4 hover:underline">{u.full_name}</Link>
                        {!u.is_active && <span className="badge bg-negative-pale text-negative-deep">Disabled</span>}
                      </p>
                      <p className="truncate text-xs text-body">{u.email}</p>
                    </div>
                    <p className="text-xs text-body xl:flex-1">
                      <span className="font-semibold tabular-nums text-ink">{formatPKR(u.total_spent)}</span> spent · {u.transactions} transactions
                      <br />Joined {formatWhen(u.created_at)} · {u.last_seen ? `last seen ${formatWhen(u.last_seen)}` : 'never logged in'}
                    </p>
                    <UserActions user={u} show={show} onChanged={reload} />
                  </li>
                ))}
              </ul>
            )}
            {users.total > PAGE && (
              <div className="mt-4 flex items-center justify-between text-sm text-body">
                <span>Showing {offset + 1}–{offset + users.items.length} of {users.total}</span>
                <span className="flex gap-2">
                  <button type="button" className="btn-ghost" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Previous</button>
                  <button type="button" className="btn-ghost" disabled={offset + PAGE >= users.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
                </span>
              </div>
            )}
          </section>

          <section className="card mt-6" aria-labelledby="activity-title">
            <h2 id="activity-title" className="font-display text-lg font-bold text-ink">Admin activity</h2>
            {activity.length === 0 ? <p className="mt-2 text-sm text-body">Nothing yet.</p> : (
              <ul className="mt-3 space-y-2 text-sm text-body">
                {activity.slice(0, 10).map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-x-4">
                    <span><span className="font-semibold text-ink">{a.admin_name ?? 'Former admin'}</span> {ACTIONS[a.action] ?? a.action} {a.target_email}</span>
                    <span className="text-xs text-mute">{formatWhen(a.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </>
  )
}
