import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ApprovalDialog from '../components/ApprovalDialog.jsx'
import PendingApprovals from '../components/PendingApprovals.jsx'

const fake = vi.hoisted(() => ({ pending: [], approve: null, rejected: [] }))
vi.mock('../services/approvalService.js', () => ({
  listPendingApprovals: async () => fake.pending,
  approveAction: (id) => fake.approve(id),
  rejectAction: async (id) => {
    fake.rejected.push(id)
    fake.pending = fake.pending.filter((a) => a.id !== id)
    return { status: 'success', message: 'Cancelled.' }
  },
}))

const soon = () => new Date(Date.now() + 300000).toISOString()
const item = (id, summary) => ({ id, summary, expires_at: soon(), action_type: 'delete_expense', target_id: 1, status: 'pending' })
const conflict = (detail) => Object.assign(new Error('x'), { response: { status: 409, data: { detail } } })

describe('ApprovalDialog', () => {
  beforeEach(() => Object.assign(fake, { pending: [], approve: null, rejected: [] }))

  it('runs nothing until Confirm is clicked, then reports the result', async () => {
    const calls = []
    fake.approve = async (id) => {
      calls.push(id)
      return { status: 'success', message: 'Deleted.' }
    }
    const onDone = vi.fn()
    render(<ApprovalDialog approval={item('a1', 'Delete expense #1')} onDone={onDone} onCancel={vi.fn()} />)
    expect(calls).toEqual([])
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    await vi.waitFor(() => expect(onDone).toHaveBeenCalledWith({ status: 'success', message: 'Deleted.' }))
    expect(calls).toEqual(['a1'])
  })

  it('disables Confirm when the server refuses (record changed) and does not reject again', async () => {
    fake.approve = async () => {
      throw conflict('This record changed after you were asked, so nothing was done.')
    }
    const onCancel = vi.fn()
    render(<ApprovalDialog approval={item('a2', 'Delete expense #2')} onDone={vi.fn()} onCancel={onCancel} />)
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('changed after you were asked')
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeDisabled()
    fireEvent.click(screen.getByText('Close', { selector: 'button' }))
    await vi.waitFor(() => expect(onCancel).toHaveBeenCalled())
    expect(fake.rejected).toEqual([])
  })

  it('Cancel records the rejection before closing', async () => {
    const onCancel = vi.fn(() => expect(fake.rejected).toEqual(['a3']))
    render(<ApprovalDialog approval={item('a3', 'Delete goal Laptop')} onDone={vi.fn()} onCancel={onCancel} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await vi.waitFor(() => expect(onCancel).toHaveBeenCalled())
  })

  it('an expired request cannot be confirmed', () => {
    const old = { ...item('a4', 'Delete'), expires_at: new Date(Date.now() - 1000).toISOString() }
    render(<ApprovalDialog approval={old} onDone={vi.fn()} onCancel={vi.fn()} />)
    expect(screen.getByText(/has expired/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeDisabled()
  })
})

describe('PendingApprovals banner', () => {
  beforeEach(() => Object.assign(fake, { pending: [], approve: null, rejected: [] }))

  it('shows nothing when nothing is waiting', async () => {
    const { container } = render(<MemoryRouter><PendingApprovals /></MemoryRouter>)
    await Promise.resolve()
    expect(container).toBeEmptyDOMElement()
  })

  it('lists waiting actions and lets the user decide one', async () => {
    fake.pending = [item('b1', 'Delete expense #9: Rs. 450 on Groceries'), item('b2', 'Forget Monthly income')]
    const onDecided = vi.fn()
    render(<MemoryRouter><PendingApprovals onDecided={onDecided} /></MemoryRouter>)
    const banner = await screen.findByRole('region', { name: 'Waiting for your confirmation' })
    expect(banner).toHaveTextContent('2 actions are waiting for your confirmation. Nothing has been changed yet.')
    fireEvent.click(within(banner).getAllByRole('button', { name: 'Review' })[1])
    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveTextContent('Forget Monthly income')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await vi.waitFor(() => expect(onDecided).toHaveBeenCalled())
    expect(fake.rejected).toEqual(['b2'])
    expect(await screen.findByText('1 action is waiting for your confirmation. Nothing has been changed yet.')).toBeInTheDocument()
  })
})
