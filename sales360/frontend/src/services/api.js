import axios from 'axios'

const TOKEN_KEY = 's360_access'
const REFRESH_KEY = 's360_refresh'

export const tokens = {
  get access() { return localStorage.getItem(TOKEN_KEY) },
  get refresh() { return localStorage.getItem(REFRESH_KEY) },
  set(access, refresh) {
    localStorage.setItem(TOKEN_KEY, access)
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api', timeout: 30000 })

api.interceptors.request.use((config) => {
  const t = tokens.access
  if (t) config.headers.Authorization = `Bearer ${t}`
  return config
})

let refreshing = null
const listeners = new Set()
export const onSessionExpired = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }

api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    const isAuthCall = original?.url?.startsWith('/auth/login') || original?.url?.startsWith('/auth/refresh')
    if (status === 401 && !original._retry && !isAuthCall && tokens.refresh) {
      original._retry = true
      try {
        refreshing = refreshing || axios.post(`${api.defaults.baseURL}/auth/refresh`, { refresh_token: tokens.refresh })
        const { data } = await refreshing
        tokens.set(data.access_token, data.refresh_token)
        original.headers.Authorization = `Bearer ${data.access_token}`
        return api(original)
      } catch (e) {
        tokens.clear()
        listeners.forEach((fn) => fn())
      } finally {
        refreshing = null
      }
    } else if (status === 401 && !isAuthCall) {
      tokens.clear()
      listeners.forEach((fn) => fn())
    }
    return Promise.reject(error)
  },
)

/** Human readable error message from any API/network error. */
export function errorMessage(err, fallback = 'Something went wrong. Please try again.') {
  if (!err) return fallback
  if (err.code === 'ECONNABORTED') return 'The request timed out. Check your connection and try again.'
  if (!err.response) return 'Cannot reach the server. Check your network connection or that the API is running.'
  const data = err.response.data
  if (data?.error?.message) return data.error.message
  if (typeof data?.detail === 'string') return data.detail
  if (err.response.status === 403) return 'You do not have permission to perform this action.'
  if (err.response.status >= 500) return 'The server encountered an error. Please try again shortly.'
  return fallback
}

export function fieldErrors(err) {
  const details = err?.response?.data?.error?.details
  if (!Array.isArray(details)) return {}
  return Object.fromEntries(details.filter((d) => d.field).map((d) => [d.field.split('.').pop(), d.message]))
}

/** Downloads a file (CSV/PDF) using the authenticated client. */
export async function download(url, filename, params) {
  const res = await api.get(url, { params, responseType: 'blob' })
  const disposition = res.headers['content-disposition'] || ''
  const match = disposition.match(/filename="?([^"]+)"?/)
  const name = filename || (match ? match[1] : 'download')
  const href = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = href
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 2000)
}

/** Opens a PDF in a new tab using the authenticated client. */
export async function openPdf(url) {
  const win = window.open('', '_blank')
  const res = await api.get(url, { responseType: 'blob' })
  const href = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
  if (win) win.location.href = href
  else window.location.href = href
}

export default api
