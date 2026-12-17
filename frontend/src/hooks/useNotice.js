import { useCallback, useEffect, useState } from 'react'

/** A dismissible success/error banner that hides itself after 5 seconds. */
export default function useNotice() {
  const [notice, setNotice] = useState(null)
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 5000)
    return () => clearTimeout(t)
  }, [notice])
  const show = useCallback((message, tone = 'positive') => setNotice({ message, tone }), [])
  const clear = useCallback(() => setNotice(null), [])
  return { notice, show, clear }
}
