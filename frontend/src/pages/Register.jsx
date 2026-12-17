import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthLayout from '../layouts/AuthLayout.jsx'
import FormField from '../components/FormField.jsx'
import useEmailCheck from '../hooks/useEmailCheck.js'
import { useAuth } from '../context/AuthContext.jsx'
import { getErrorMessage, getFieldErrors } from '../services/api.js'
import { validateRegistration } from '../utils/validation.js'

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ fullName: '', email: location.state?.email ?? '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const { result, check } = useEmailCheck(form.email)
  const taken = result?.exists
  const emailProblem = taken || result?.valid === false

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    const next = validateRegistration(form)
    setErrors(next)
    if (Object.keys(next).length || emailProblem) return

    setSubmitting(true)
    setServerError('')
    try {
      await register(form.fullName.trim(), form.email.trim(), form.password)
      navigate('/', { replace: true })
    } catch (err) {
      const fields = getFieldErrors(err)
      if (fields.full_name) fields.fullName = fields.full_name
      setErrors(fields)
      setServerError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout title="Create your account" subtitle="Start tracking your spending in under a minute.">
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {serverError && (
          <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
            {serverError}
          </div>
        )}
        <FormField label="Full name" autoComplete="name" value={form.fullName} onChange={update('fullName')} error={errors.fullName} />
        <FormField label="Email" type="email" autoComplete="email" value={form.email} onChange={update('email')} onBlur={check}
          hint={result && !emailProblem ? '✓ This email can be used.' : undefined}
          error={errors.email ?? (taken ? (
            <>
              This email already has an account.{' '}
              <Link to="/login" state={{ email: form.email }} className="font-semibold underline underline-offset-4">Log in instead</Link>
            </>
          ) : emailProblem ? result.message : undefined)} />
        <FormField
          label="Password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={update('password')}
          error={errors.password}
        />
        <FormField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={form.confirm}
          onChange={update('confirm')}
          error={errors.confirm}
        />
        <button type="submit" className="btn-primary w-full" disabled={submitting}>
          {submitting ? 'Creating account…' : 'Create account'}
        </button>
        <p className="text-xs text-mute">The administrator of this PaisaPal can view the records in your account. Opening them is logged.</p>
      </form>
      <p className="mt-6 text-center text-sm text-body">
        Already have an account?{' '}
        <Link to="/login" className="font-semibold text-ink underline underline-offset-4">
          Log in
        </Link>
      </p>
    </AuthLayout>
  )
}
