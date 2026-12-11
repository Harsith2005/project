let DEFAULT_CURRENCY = 'USD'
export const setDefaultCurrency = (c) => { if (c) DEFAULT_CURRENCY = c }

export function money(value, currency, opts = {}) {
  currency = currency || DEFAULT_CURRENCY
  const n = Number(value ?? 0)
  if (Number.isNaN(n)) return '—'
  try {
    return new Intl.NumberFormat(undefined, {
      style: 'currency', currency, maximumFractionDigits: opts.compact ? 1 : 2,
      notation: opts.compact ? 'compact' : 'standard',
    }).format(n)
  } catch {
    return `${currency} ${n.toFixed(2)}`
  }
}

export function compact(value) {
  return new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(Number(value || 0))
}

// API datetimes are naive UTC ("2026-12-10T08:00:00"); dates are "YYYY-MM-DD".
export function parseUtc(v) {
  if (!v) return null
  if (v instanceof Date) return v
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(v) || v.length <= 10 ? v : `${v}Z`)
}

export function fmtDate(v) {
  if (!v) return '—'
  const d = v.length === 10 ? new Date(`${v}T00:00:00`) : parseUtc(v)
  return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' })
}

export function fmtDateTime(v) {
  if (!v) return '—'
  return parseUtc(v).toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function timeAgo(v) {
  if (!v) return ''
  const diff = (Date.now() - parseUtc(v).getTime()) / 1000
  const abs = Math.abs(diff)
  const units = [['y', 31536000], ['mo', 2592000], ['d', 86400], ['h', 3600], ['m', 60]]
  for (const [u, s] of units) {
    if (abs >= s) {
      const n = Math.floor(abs / s)
      return diff >= 0 ? `${n}${u} ago` : `in ${n}${u}`
    }
  }
  return 'just now'
}

export function minutesLabel(mins) {
  if (mins === null || mins === undefined) return '—'
  const neg = mins < 0
  const a = Math.abs(mins)
  const h = Math.floor(a / 60)
  const m = a % 60
  const s = h ? `${h}h ${m}m` : `${m}m`
  return neg ? `${s} overdue` : `${s} left`
}

export const labelize = (s) => (s ? String(s).replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase()) : '—')

export const initials = (name = '') => name.split(' ').filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase()

export const todayISO = () => {
  const d = new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export const addDaysISO = (n, from = todayISO()) => {
  const d = new Date(`${from}T00:00:00`)
  d.setDate(d.getDate() + n)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export const uid = () => (crypto?.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`)
