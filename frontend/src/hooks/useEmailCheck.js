import { useCallback, useState } from 'react'
import { checkEmail } from '../services/authService.js'
import { isEmail } from '../utils/validation.js'

const key = (email) => email.trim().toLowerCase()

/**
 * Asks the backend whether an email is valid and registered. `result` always belongs to the email typed
 * right now: an answer for an older text is ignored. If the check itself fails, the form still works.
 */
export default function useEmailCheck(email) {
  const [answer, setAnswer] = useState(null)
  const check = useCallback(async () => {
    if (!isEmail(email)) return
    try {
      const result = await checkEmail(key(email))
      setAnswer({ ...result, for: key(email) })
    } catch {
      // offline or too many checks: the backend still validates when the form is sent
    }
  }, [email])
  return { result: answer?.for === key(email) ? answer : null, check }
}
