import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from '../App.jsx'
import { AuthProvider } from '../context/AuthContext.jsx'
import { TOKEN_KEY } from '../services/api.js'

const server = vi.hoisted(() => ({ me: null, login: null, checks: {}, calls: [] }))
vi.mock('../services/authService.js', () => ({
  checkEmail: async (email) => server.checks[email] ?? { valid: true, exists: false },
  login: async (body) => server.login(body),
  register: async (body) => server.calls.push(['register', body]),
  forgotPassword: async (email) => server.calls.push(['forgot', email]),
  resetPassword: async (body) => server.calls.push(['reset', body]),
  getMe: async () => server.me,
  logout: async () => {},
}))
vi.mock('../services/approvalService.js', () => ({
  listPendingApprovals: async () => [],
  approveAction: async (id) => { server.calls.push(['approve', id]); return { message: 'Deleted Ali Khan and all their records.' } },
  rejectAction: async () => ({}),
}))
const ali = { id: 2, full_name: 'Ali Khan', email: 'ali@gmail.com', role: 'user', is_active: true, created_at: '2026-12-10T10:00:00Z', last_seen: null, transactions: 3, total_spent: 850.5 }
vi.mock('../services/adminService.js', () => ({
  getOverview: async () => ({ users: 1, active: 1, disabled: 0, new_this_week: 1, transactions: 3, total_spent: 850.5 }),
  getUsers: async () => ({ total: 1, items: [ali] }),
  getActivity: async () => [],
  requestDeleteUser: async () => ({ id: 'a'.repeat(32), summary: 'Delete the account of Ali Khan', expires_at: new Date(Date.now() + 300000).toISOString() }),
}))

const open = (path) => render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
function leaveEmail(value) {
  type('Email', value)
  fireEvent.blur(screen.getByLabelText('Email'))
}

beforeEach(() => {
  sessionStorage.clear()
  Object.assign(server, { me: null, login: null, checks: {}, calls: [] })
})

describe('email check', () => {
  it('login says when no account uses the email, and links to sign-up', async () => {
    open('/login')
    leaveEmail('nobody@gmail.com')
    expect(await screen.findByText(/No account uses this email/)).toBeInTheDocument()
    type('Email', 'nobody2@gmail.com') // the old answer must not stay under a different email
    expect(screen.queryByText(/No account uses this email/)).not.toBeInTheDocument()
  })

  it('sign-up stops an email that exists or cannot receive mail', async () => {
    server.checks = { 'ali@gmail.com': { valid: true, exists: true }, 'a@gmial-x.com': { valid: false, exists: false, message: 'gmial-x.com cannot receive email.' } }
    open('/register')
    leaveEmail('ali@gmail.com')
    expect(await screen.findByText(/already has an account/)).toBeInTheDocument()
    leaveEmail('a@gmial-x.com')
    expect(await screen.findByText('gmial-x.com cannot receive email.')).toBeInTheDocument()
    type('Full name', 'A')
    type('Password', 'secret123!')
    type('Confirm password', 'secret123!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(server.calls).toEqual([])
  })
})

it('sign-up asks for a special character in the password', () => {
  open('/register')
  type('Password', 'secret123')
  fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
  expect(screen.getByText(/at least one special character/)).toBeInTheDocument()
})

it('forgotten password: ask, enter the code, return to log in', async () => {
  server.checks = { 'ali@gmail.com': { valid: true, exists: true } }
  open('/login')
  type('Email', 'ali@gmail.com')
  fireEvent.click(screen.getByRole('link', { name: 'Forgot password?' }))
  expect(screen.getByLabelText('Email')).toHaveValue('ali@gmail.com')
  fireEvent.click(screen.getByRole('button', { name: 'Email me a code' }))
  expect(await screen.findByText(/We sent a code to ali@gmail.com/)).toBeInTheDocument()
  type('Reset code', 'ABCD-2345')
  type('New password', 'brand-new-9!')
  type('Confirm new password', 'brand-new-9!')
  fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
  expect(await screen.findByText(/Your password was changed/)).toBeInTheDocument()
  expect(server.calls).toEqual([['forgot', 'ali@gmail.com'], ['reset', { email: 'ali@gmail.com', code: 'ABCD-2345', password: 'brand-new-9!' }]])
})

describe('admin', () => {
  it('opens on the admin page after login, deletes only after confirming', async () => {
    server.login = () => ({ access_token: 't', user: { id: 1, full_name: 'Boss', email: 'boss@gmail.com', role: 'admin' } })
    open('/login')
    type('Email', 'boss@gmail.com')
    type('Password', 'x')
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('heading', { name: 'Manage PaisaPal' })).toBeInTheDocument()

    fireEvent.click(await screen.findByRole('button', { name: 'Delete Ali Khan' }))
    const dialog = await screen.findByRole('dialog')
    expect(server.calls).toEqual([])
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete user' }))
    expect(await screen.findByText('Deleted Ali Khan and all their records.')).toBeInTheDocument()
    expect(server.calls).toEqual([['approve', 'a'.repeat(32)]])
  })

  it('is hidden from normal accounts', async () => {
    sessionStorage.setItem(TOKEN_KEY, 't')
    server.me = { id: 2, full_name: 'Ali Khan', email: 'ali@gmail.com', role: 'user' }
    open('/admin')
    await waitFor(() => expect(screen.getAllByRole('link', { name: 'Dashboard' })[0]).toHaveAttribute('aria-current', 'page'))
    expect(screen.queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument()
  })
})
