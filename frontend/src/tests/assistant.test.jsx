import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Assistant from '../pages/Assistant.jsx'

// Plain functions (not vi.fn) so rejected promises are only seen by the page, which handles them.
const fake = vi.hoisted(() => ({ send: null, sent: [], conversations: [], detail: null, approved: [] }))

vi.mock('../services/agentService.js', () => ({
  sendMessage: (args) => {
    fake.sent.push(args)
    return fake.send(args)
  },
  listConversations: async () => fake.conversations,
  getConversation: async () => {
    if (fake.hold) return new Promise(() => {}) // history still loading
    if (!fake.detail) throw Object.assign(new Error('nf'), { response: { status: 404 } })
    return fake.detail
  },
  deleteConversation: async () => {},
  savedConversationId: () => null,
  rememberConversationId: () => {},
  newId: () => `id${Math.random().toString(16).slice(2, 14)}`,
}))

vi.mock('../services/approvalService.js', () => ({
  approveAction: async (id) => {
    fake.approved.push(id)
    return { status: 'success', message: 'Expense deleted.' }
  },
  rejectAction: async () => ({}),
}))

const reply = (over) => ({ conversation_id: 'c', reply: 'ok', status: 'completed', intent: 'X', tool_calls: [], data: null, ...over })

async function type(message) {
  const box = await screen.findByLabelText('Message')
  fireEvent.change(box, { target: { value: message } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

describe('AI Assistant page', () => {
  beforeEach(() => {
    Object.assign(fake, { send: null, sent: [], conversations: [], detail: null, approved: [], hold: false })
  })

  it('shows examples, sends a message and shows the reply with what was done', async () => {
    fake.send = async () => reply({
      reply: 'Your expense of Rs. 850 has been recorded under Groceries, dated today.',
      tool_calls: [{ tool: 'add_expense', status: 'success', message: 'Expense recorded.' }],
    })
    render(<Assistant />)
    expect(await screen.findByText('How can I help with your money today?')).toBeInTheDocument()
    await type('I spent Rs. 850 on groceries today.')
    expect(await screen.findByText(/has been recorded under Groceries/)).toBeInTheDocument()
    expect(screen.getByText('Recorded transaction')).toBeInTheDocument()
    expect(fake.sent[0].message).toBe('I spent Rs. 850 on groceries today.')
    expect(fake.sent[0].messageId).toBeTruthy()
  })

  it('offers numbered choices as buttons and sends the number', async () => {
    fake.send = async ({ message }) => message === '2'
      ? reply({ reply: 'Updated expense #7.' })
      : reply({ status: 'needs_clarification', reply: 'I found 2 matching expenses. Which one?',
        data: { candidates: [{ kind: 'expense', id: 3, label: 'Rs. 500 Transport' }, { kind: 'expense', id: 7, label: 'Rs. 700 Transport' }] } })
    render(<Assistant />)
    await type('Change yesterday transport to 450')
    expect(await screen.findByText('Needs your answer')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /2\. Rs\. 700 Transport/ }))
    expect(await screen.findByText('Updated expense #7.')).toBeInTheDocument()
    expect(fake.sent.map((s) => s.message)).toEqual(['Change yesterday transport to 450', '2'])
  })

  it('opens the confirmation dialog for deletions and only the button approves', async () => {
    const approval = { id: 'a'.repeat(32), summary: 'Delete expense #2: Rs. 450', expires_at: new Date(Date.now() + 300000).toISOString() }
    fake.send = async () => reply({ status: 'awaiting_approval', reply: 'Please confirm. Nothing has been deleted yet.', data: { approval } })
    render(<Assistant />)
    await type('Delete the vegetables expense')
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Delete expense #2: Rs. 450')).toBeInTheDocument()
    expect(fake.approved).toEqual([])
    // the server writes the real outcome into the conversation; the page reloads it
    fake.detail = { conversation_id: 'c', title: 'Delete', turns: 1, open_approval: null, messages: [
      { role: 'user', content: 'Delete the vegetables expense' },
      { role: 'assistant', content: 'Confirmed by you and done: Delete expense #2: Rs. 450.', status: 'completed' },
    ] }
    fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm' }))
    expect(await screen.findByText('Confirmed by you and done: Delete expense #2: Rs. 450.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(fake.approved).toEqual([approval.id])
  })

  it('shows a clear error and retries with the SAME message id', async () => {
    let calls = 0
    fake.send = async () => {
      calls += 1
      if (calls === 1) {
        throw Object.assign(new Error('x'), { response: { status: 503, data: { detail: 'The AI service is temporarily unavailable.' } } })
      }
      return reply({ reply: 'Recorded.' })
    }
    render(<Assistant />)
    await type('Spent 500 on food')
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
    fireEvent.click(screen.getByRole('button', { name: /Try again/ }))
    expect(await screen.findByText('Recorded.')).toBeInTheDocument()
    expect(fake.sent[1].messageId).toBe(fake.sent[0].messageId)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('restores the conversation and its open approval', async () => {
    fake.detail = {
      conversation_id: 'c', title: 'Delete', turns: 1,
      messages: [{ role: 'user', content: 'Delete it' }, { role: 'assistant', content: 'Please confirm.', status: 'awaiting_approval' }],
      open_approval: { id: 'b'.repeat(32), summary: 'Delete expense #1', expires_at: new Date(Date.now() + 300000).toISOString() },
    }
    fake.conversations = [{ conversation_id: 'c', title: 'Delete', turns: 1, updated_at: null }]
    render(<Assistant />)
    expect(await screen.findByText('Please confirm.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Review and confirm' }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })

  it('does not send empty messages', async () => {
    render(<Assistant />)
    await screen.findByLabelText('Message')
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })

  it('cannot send while the conversation is still loading (it would be overwritten)', async () => {
    fake.hold = true
    fake.send = async () => reply()
    render(<Assistant />)
    fireEvent.change(await screen.findByLabelText('Message'), { target: { value: 'hello' } })
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    expect(screen.getByText('Loading conversation…')).toBeInTheDocument()
    expect(fake.sent).toEqual([])
  })
})
