import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import CategorySuggest from '../components/expenses/CategorySuggest.jsx'

// A plain function (not vi.fn) so a rejected promise is only seen by the component, which handles it.
const fake = vi.hoisted(() => ({ impl: null, calls: [] }))
vi.mock('../services/aiService.js', () => ({
  suggestCategory: (description) => {
    fake.calls.push(description)
    return fake.impl(description)
  },
}))

describe('CategorySuggest', () => {
  beforeEach(() => {
    fake.impl = null
    fake.calls = []
  })

  it('is disabled until there is a description', () => {
    render(<CategorySuggest description=" " onPick={vi.fn()} />)
    expect(screen.getByRole('button', { name: /Suggest with AI/ })).toBeDisabled()
  })

  it('fills in the suggestion and explains it', async () => {
    fake.impl = async () => ({ category: 'Groceries', confidence: 'high', reason: 'vegetables', source: 'gemini', model: 'm' })
    const onPick = vi.fn()
    render(<CategorySuggest description="Bought vegetables" onPick={onPick} />)
    fireEvent.click(screen.getByRole('button', { name: /Suggest with AI/ }))
    await waitFor(() => expect(onPick).toHaveBeenCalledWith('Groceries'))
    expect(fake.calls).toEqual(['Bought vegetables'])
    expect(screen.getByRole('status')).toHaveTextContent('AI suggested Groceries (high confidence: vegetables). You can change it.')
  })

  it('shows a clear message when AI is unavailable and picks nothing', async () => {
    fake.impl = async () => {
      throw Object.assign(new Error('Request failed with status code 503'), {
        response: { status: 503, data: { detail: 'The AI service (Google Gemini) is temporarily unavailable. Please try again shortly.' } },
      })
    }
    const onPick = vi.fn()
    render(<CategorySuggest description="Paid for a taxi" onPick={onPick} />)
    fireEvent.click(screen.getByRole('button', { name: /Suggest with AI/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
    expect(onPick).not.toHaveBeenCalled()
  })
})
