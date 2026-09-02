import { useCallback, useEffect, useState } from 'react'
import { ApiError, apiFetch } from '../lib/api'

type State<T> = {
  data: T | null
  loading: boolean
  error: ApiError | null
}

/**
 * Fetches once when the path changes, and again on `retry()`.
 *
 * The request is aborted if the component unmounts first, so navigating away
 * from a slow page never sets state on something that has gone.
 */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<State<T>>({ data: null, loading: path !== null, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (path === null) {
      setState({ data: null, loading: false, error: null })
      return
    }

    const controller = new AbortController()
    setState((current) => ({ ...current, loading: true, error: null }))

    apiFetch<T>(path, { signal: controller.signal })
      .then((data) => setState({ data, loading: false, error: null }))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({
          data: null,
          loading: false,
          error: error instanceof ApiError ? error : new ApiError('Something went wrong.', 0),
        })
      })

    return () => controller.abort()
  }, [path, attempt])

  const retry = useCallback(() => setAttempt((n) => n + 1), [])

  return { ...state, retry }
}
