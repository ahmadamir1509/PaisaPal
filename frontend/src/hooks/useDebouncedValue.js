import { useEffect, useState } from 'react'

/** Returns `value` only after it stops changing for `delay` ms (used for search-as-you-type). */
export default function useDebouncedValue(value, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return debounced
}
