import { useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader.jsx'
import Icon from '../components/Icon.jsx'
import Notice from '../components/Notice.jsx'
import Spinner from '../components/Spinner.jsx'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import GoalCard from '../components/goals/GoalCard.jsx'
import GoalFormModal from '../components/goals/GoalFormModal.jsx'
import ContributeModal from '../components/goals/ContributeModal.jsx'
import useNotice from '../hooks/useNotice.js'
import { listGoals, requestDeleteGoal } from '../services/goalService.js'
import { getErrorMessage } from '../services/api.js'

const EXAMPLES = [
  { goal_type: 'savings_target', name: 'New laptop', target_amount: 50000 },
  { goal_type: 'monthly_savings', name: 'Save every month', target_amount: 10000 },
  { goal_type: 'spending_reduction', name: 'Shop less', category: 'Shopping', target_percent: 20 },
]

export default function Goals() {
  const [state, setState] = useState({ loading: true, goals: null, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [form, setForm] = useState(null)          // { goal?, preset? }
  const [contributing, setContributing] = useState(null)
  const [approval, setApproval] = useState(null)
  const { notice, show, clear } = useNotice()

  useEffect(() => {
    let active = true
    listGoals()
      .then((goals) => active && setState({ loading: false, goals, error: '' }))
      .catch((err) => active && setState({ loading: false, goals: null, error: getErrorMessage(err) }))
    return () => {
      active = false
    }
  }, [reloadKey])

  function reload(message) {
    if (message) show(message)
    setState((s) => ({ ...s, loading: true }))
    setReloadKey((k) => k + 1)
  }

  async function startDelete(goal) {
    try {
      setApproval((await requestDeleteGoal(goal.id)).approval)
    } catch (err) {
      show(getErrorMessage(err), 'negative')
    }
  }

  const goals = state.goals ?? []
  const active = goals.filter((g) => g.status === 'active')
  const past = goals.filter((g) => g.status !== 'active')
  const cardProps = { onContribute: setContributing, onEdit: (g) => setForm({ goal: g }), onDelete: startDelete }

  return (
    <>
      <PageHeader
        eyebrow="Plan"
        title="Goals"
        description="Targets PaisaPal remembers for you. Progress is calculated from your real records."
        actions={
          <button type="button" className="btn-primary" onClick={() => setForm({})}>
            <Icon name="plus" className="h-5 w-5" /> New goal
          </button>
        }
      />
      <Notice notice={notice} onDismiss={clear} />

      {state.error ? (
        <div className="card text-center" role="alert">
          <p className="text-sm text-negative-deep">{state.error}</p>
          <button type="button" className="btn-outline mt-4" onClick={() => reload()}>Try again</button>
        </div>
      ) : !state.goals ? (
        <div className="card"><Spinner className="justify-center py-16" label="Loading goals…" /></div>
      ) : goals.length === 0 ? (
        <section className="card flex flex-col items-center px-6 py-14 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-pale text-brand-deep">
            <Icon name="target" className="h-6 w-6" />
          </span>
          <h2 className="mt-4 text-xl font-semibold text-ink">Set your first goal</h2>
          <p className="mt-1 max-w-md text-sm text-body">Pick an example to start from, or create your own.</p>
          <div className="mt-6 grid w-full max-w-2xl gap-3 sm:grid-cols-3">
            {EXAMPLES.map((ex) => (
              <button key={ex.goal_type} type="button" onClick={() => setForm({ preset: ex })}
                className="press rounded-2xl p-4 text-left text-sm hover:bg-brand-pale">
                <span className="font-semibold text-ink">{ex.name}</span>
                <span className="mt-1 block text-xs text-body">
                  {ex.goal_type === 'spending_reduction' ? `Cut ${ex.category} by ${ex.target_percent}%` : `Rs. ${ex.target_amount.toLocaleString()}`}
                </span>
              </button>
            ))}
          </div>
        </section>
      ) : (
        <div className={`space-y-8 transition-opacity ${state.loading ? 'opacity-50' : ''}`} aria-busy={state.loading}>
          {active.length > 0 ? (
            <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
              {active.map((g) => <GoalCard key={g.id} goal={g} {...cardProps} />)}
            </div>
          ) : (
            <p className="card text-sm text-body">No active goals. Create a new one to keep going.</p>
          )}
          {past.length > 0 && (
            <section aria-labelledby="past-goals">
              <h2 id="past-goals" className="eyebrow mb-3">Completed and cancelled</h2>
              <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
                {past.map((g) => <GoalCard key={g.id} goal={g} {...cardProps} />)}
              </div>
            </section>
          )}
        </div>
      )}

      {form && (
        <GoalFormModal goal={form.goal} preset={form.preset} onClose={() => setForm(null)}
          onSaved={(res) => { setForm(null); reload(res.message) }} />
      )}
      {contributing && (
        <ContributeModal goal={contributing} onClose={() => setContributing(null)}
          onSaved={(res) => { setContributing(null); reload(res.message) }} />
      )}
      {approval && (
        <ApprovalDialog approval={approval} confirmLabel="Delete goal"
          onCancel={() => { setApproval(null); show('Deletion cancelled. Nothing was changed.') }}
          onDone={(res) => { setApproval(null); reload(res.message) }} />
      )}
    </>
  )
}
