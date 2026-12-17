import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthLayout from '../layouts/AuthLayout.jsx'
import FormField from '../components/FormField.jsx'
import { homeFor, useAuth } from '../context/AuthContext.jsx'
import useEmailCheck from '../hooks/useEmailCheck.js'
import { isEmail } from '../utils/validation.js'
import { getErrorMessage } from '../services/api.js'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: location.state?.email ?? '', password: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const { result, check } = useEmailCheck(form.email)
  const unknown = result && !result.exists

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    const next = {}
    if (!isEmail(form.email)) next.email = 'Enter a valid email address.'
    if (!form.password) next.password = 'Enter your password.'
    setErrors(next)
    if (Object.keys(next).length) return

    setSubmitting(true)
    setServerError('')
    try {
      const user = await login(form.email.trim(), form.password)
      navigate(homeFor(user, location.state?.from), { replace: true })
    } catch (err) {
      setServerError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout title="Log in" subtitle="Welcome back. Pick up where you left off.">
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {location.state?.message && !serverError && (
          <div className="rounded-2xl bg-positive-pale p-4 text-sm text-positive-deep" role="status">{location.state.message}</div>
        )}
        {serverError && (
          <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
            {serverError}
          </div>
        )}
        <FormField label="Email" type="email" autoComplete="email" value={form.email} onChange={update('email')} onBlur={check}
          error={errors.email ?? (unknown ? (
            <>
              No account uses this email.{' '}
              <Link to="/register" state={{ email: form.email }} className="font-semibold underline underline-offset-4">Create one</Link>
            </>
          ) : undefined)} />
        <FormField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={form.password}
          onChange={update('password')}
          error={errors.password}
        />
        <p className="!mt-3 text-right text-sm">
          <Link to="/forgot-password" state={{ email: form.email }} className="font-semibold text-ink underline underline-offset-4">Forgot password?</Link>
        </p>
        <button type="submit" className="btn-primary w-full" disabled={submitting}>
          {submitting ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-body">
        New to PaisaPal?{' '}
        <Link to="/register" className="font-semibold text-ink underline underline-offset-4">
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}
