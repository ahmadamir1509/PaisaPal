import { useState } from 'react'
import Icon from '../Icon.jsx'
import { suggestCategory } from '../../services/aiService.js'
import { getErrorMessage } from '../../services/api.js'

/**
 * "Suggest with AI": asks the backend (which asks Gemini) for a category.
 * The suggestion is only filled into the form; the user can change it before saving.
 */
export default function CategorySuggest({ description, onPick }) {
  const [state, setState] = useState({ status: 'idle', result: null, error: '' })
  const text = description.trim()
  const loading = state.status === 'loading'

  async function ask() {
    setState({ status: 'loading', result: null, error: '' })
    try {
      const result = await suggestCategory(text)
      onPick(result.category)
      setState({ status: 'done', result, error: '' })
    } catch (err) {
      setState({ status: 'error', result: null, error: getErrorMessage(err) })
    }
  }

  return (
    <div className="space-y-2">
      <button type="button" className="btn-ghost -ml-2 py-1.5 text-sm" onClick={ask} disabled={loading || text.length < 2}
        title={text.length < 2 ? 'Write a short description first' : undefined}>
        <Icon name="chat" className="h-4 w-4" />
        {loading ? 'Asking AI…' : 'Suggest with AI'}
      </button>
      {text.length < 2 && state.status === 'idle' && (
        <p className="text-xs text-mute">Write a description first, then let AI pick the category.</p>
      )}
      {state.status === 'done' && (
        <p className="rounded-2xl neu-inset-sm px-3 py-2 text-xs text-body" role="status">
          AI suggested <span className="font-semibold text-ink">{state.result.category}</span>
          {' '}({state.result.confidence} confidence{state.result.reason ? `: ${state.result.reason}` : ''}).
          {' '}You can change it.
        </p>
      )}
      {state.status === 'error' && (
        <p className="rounded-2xl bg-warning-pale px-3 py-2 text-xs text-warning-deep" role="alert">
          {state.error} Choose a category yourself.
        </p>
      )}
    </div>
  )
}
