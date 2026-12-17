import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import AuthLayout from '../layouts/AuthLayout.jsx'
import FormField from '../components/FormField.jsx'
import useEmailCheck from '../hooks/useEmailCheck.js'
import { forgotPassword, resetPassword } from '../services/authService.js'
import { getErrorMessage } from '../services/api.js'
import { isEmail, passwordProblem } from '../utils/validation.js'

/** Step 1: have a one-time code emailed. Step 2: use the code to choose a new password. */
export default function ForgotPassword() {
  const navigate = useNavigate()
  const location = useLocation()
  const [step, setStep] = useState('ask')
  const [form, setForm] = useState({ email: location.state?.email ?? '', code: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const { result, check } = useEmailCheck(form.email)
  const unknown = result && !result.exists ? 'No account uses this email.' : undefined

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function submit(e) {
    e.preventDefault()
    const next = {}
    if (!isEmail(form.email)) next.email = 'Enter a valid email address.'
    if (step === 'code') {
      if (!form.code.trim()) next.code = 'Enter the code from the email.'
      const problem = passwordProblem(form.password)
      if (problem) next.password = problem
      if (form.confirm !== form.password) next.confirm = 'Passwords do not match.'
    }
    setErrors(next)
    if (Object.keys(next).length || unknown) return

    setBusy(true)
    setServerError('')
    try {
      if (step === 'ask') {
        await forgotPassword(form.email.trim())
        setSent(true)
        setStep('code')
      } else {
        await resetPassword({ email: form.email.trim(), code: form.code.trim(), password: form.password })
        navigate('/login', { replace: true, state: { email: form.email.trim(), message: 'Your password was changed. Log in with the new one.' } })
      }
    } catch (err) {
      setServerError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  function go(to) {
    setStep(to)
    setErrors({})
    setServerError('')
  }

  const asking = step === 'ask'
  return (
    <AuthLayout title={asking ? 'Forgot your password?' : 'Choose a new password'}
      subtitle={asking ? 'We will email you a one-time code to set a new one.' : 'Enter the code from the email. It works once, for 30 minutes.'}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {serverError && <div className="rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">{serverError}</div>}
        {sent && !asking && !serverError && (
          <div className="rounded-2xl bg-positive-pale p-4 text-sm text-positive-deep" role="status">
            We sent a code to {form.email.trim()}. If you cannot find it, look in Spam.
          </div>
        )}
        <FormField label="Email" type="email" autoComplete="email" value={form.email} onChange={update('email')} onBlur={check}
          error={errors.email ?? unknown} />
        {!asking && (
          <>
            <FormField label="Reset code" autoComplete="one-time-code" placeholder="XXXX-XXXX" maxLength={20} value={form.code}
              onChange={update('code')} error={errors.code} />
            <FormField label="New password" type="password" autoComplete="new-password" value={form.password} onChange={update('password')} error={errors.password} />
            <FormField label="Confirm new password" type="password" autoComplete="new-password" value={form.confirm} onChange={update('confirm')} error={errors.confirm} />
          </>
        )}
        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {asking ? (busy ? 'Sending…' : 'Email me a code') : busy ? 'Saving…' : 'Change password'}
        </button>
        <button type="button" className="btn-ghost w-full" onClick={() => go(asking ? 'code' : 'ask')}>
          {asking ? 'I already have a code' : 'Send a new code'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-body">
        <Link to="/login" className="font-semibold text-ink underline underline-offset-4">Back to log in</Link>
      </p>
    </AuthLayout>
  )
}
