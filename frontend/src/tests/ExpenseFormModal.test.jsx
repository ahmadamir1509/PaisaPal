import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ExpenseFormModal from '../components/expenses/ExpenseFormModal.jsx'
import * as expenseService from '../services/expenseService.js'

afterEach(() => vi.restoreAllMocks())

describe('ExpenseFormModal', () => {
  it('blocks a negative amount without calling the API', async () => {
    const spy = vi.spyOn(expenseService, 'createExpense')
    render(<ExpenseFormModal expense={null} onClose={() => {}} onSaved={() => {}} />)
    fireEvent.change(screen.getByLabelText('Amount (Rs.)'), { target: { value: '-500' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Food' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add expense' }))
    expect(await screen.findByText('Amount must be greater than zero.')).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()
  })

  it('sends a valid expense with an idempotency key, reusing it on retry', async () => {
    const spy = vi
      .spyOn(expenseService, 'createExpense')
      .mockRejectedValueOnce(new Error('Network Error'))
      .mockResolvedValueOnce({ status: 'success', message: 'Recorded' })
    const onSaved = vi.fn()
    render(<ExpenseFormModal expense={null} onClose={() => {}} onSaved={onSaved} />)
    fireEvent.change(screen.getByLabelText('Amount (Rs.)'), { target: { value: '850' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Groceries' } })

    fireEvent.click(screen.getByRole('button', { name: 'Add expense' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the PaisaPal backend')
    fireEvent.click(screen.getByRole('button', { name: 'Add expense' }))
    await waitFor(() => expect(onSaved).toHaveBeenCalled())

    const [firstPayload, firstKey] = spy.mock.calls[0]
    const [, secondKey] = spy.mock.calls[1]
    expect(firstPayload).toMatchObject({ amount: '850', category: 'Groceries', transaction_type: 'expense' })
    expect(firstKey).toBeTruthy()
    expect(secondKey).toBe(firstKey) // a retry cannot create a duplicate
  })

  it('sends only changed fields when editing', async () => {
    const spy = vi.spyOn(expenseService, 'updateExpense').mockResolvedValue({ status: 'success', message: 'Updated' })
    const expense = {
      id: 7, amount: 500, category: 'Transport', description: 'taxi',
      transaction_date: '2026-12-16', transaction_type: 'expense',
    }
    render(<ExpenseFormModal expense={expense} onClose={() => {}} onSaved={() => {}} />)
    fireEvent.change(screen.getByLabelText('Amount (Rs.)'), { target: { value: '450' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(spy).toHaveBeenCalledWith(7, { amount: '450' }))
  })
})
