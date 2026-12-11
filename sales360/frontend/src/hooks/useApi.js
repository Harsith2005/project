import { useCallback, useEffect, useRef, useState } from 'react'
import api, { errorMessage } from '../services/api'
import { useUI } from '../contexts/UIContext'

/** GET a resource; re-fetches when url/params change. */
export function useFetch(url, params, { enabled = true } = {}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(!!enabled)
  const [error, setError] = useState(null)
  const key = JSON.stringify(params || {})
  const seq = useRef(0)

  const load = useCallback(async () => {
    if (!enabled || !url) return
    const mine = ++seq.current
    setLoading(true)
    setError(null)
    try {
      const res = await api.get(url, { params: JSON.parse(key) })
      if (mine === seq.current) setData(res.data)
    } catch (e) {
      if (mine === seq.current) setError(errorMessage(e))
    } finally {
      if (mine === seq.current) setLoading(false)
    }
  }, [url, key, enabled])

  useEffect(() => { load() }, [load])
  return { data, loading, error, reload: load, setData }
}

/** Wraps a mutating call with loading state, toasts and error handling. */
export function useAction() {
  const { toast } = useUI()
  const [busy, setBusy] = useState(false)
  const run = useCallback(async (fn, successMessage) => {
    if (busy) return undefined // prevents duplicate submissions
    setBusy(true)
    try {
      const result = await fn()
      if (successMessage) toast(successMessage, 'success')
      return result
    } catch (e) {
      toast(errorMessage(e), 'error', 7000)
      throw e
    } finally {
      setBusy(false)
    }
  }, [busy, toast])
  return { busy, run }
}

export function useDebounce(value, delay = 350) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return v
}

/** Common list state: page, search, sort, filters. */
export function useListState(initial = {}) {
  const [state, setState] = useState({ page: 1, page_size: 20, search: '', sort: undefined, ...initial })
  const update = (patch) => setState((s) => ({ ...s, page: 'page' in patch ? patch.page : 1, ...patch }))
  const debounced = useDebounce(state.search)
  const params = Object.fromEntries(
    Object.entries({ ...state, search: debounced }).filter(([, v]) => v !== '' && v !== undefined && v !== null),
  )
  return { state, update, params }
}
