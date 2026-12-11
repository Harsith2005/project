import { Link } from 'react-router-dom'
import { AlertCircle, ChevronRight, Inbox, Loader2, RefreshCw } from 'lucide-react'
import { initials, labelize } from '../../utils/format'

export function Spinner({ className = 'h-4 w-4' }) {
  return <Loader2 className={`animate-spin ${className}`} aria-hidden />
}

export function Button({ variant = 'primary', size, loading, icon: Icon, children, className = '', ...props }) {
  return (
    <button className={`btn-${variant} ${size === 'sm' ? 'btn-sm' : ''} ${className}`} disabled={loading || props.disabled} {...props}>
      {loading ? <Spinner /> : Icon ? <Icon className="h-4 w-4" aria-hidden /> : null}
      {children}
    </button>
  )
}

const TONES = {
  gray: 'bg-slate-50 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700',
  indigo: 'bg-primary-50 text-primary-700 ring-primary-200 dark:bg-primary-500/10 dark:text-primary-200 dark:ring-primary-500/30',
  violet: 'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-200 dark:ring-violet-500/30',
  green: 'bg-green-50 text-green-700 ring-green-200 dark:bg-green-500/10 dark:text-green-300 dark:ring-green-500/30',
  amber: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30',
  red: 'bg-red-50 text-red-700 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/30',
  blue: 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-500/10 dark:text-sky-300 dark:ring-sky-500/30',
}

const STATUS_TONE = {
  // generic
  new: 'blue', open: 'blue', draft: 'gray', pending: 'gray', scheduled: 'blue', active: 'green', inactive: 'gray',
  completed: 'green', cancelled: 'gray', blocked: 'red', overdue: 'red', failed: 'red', rejected: 'red',
  in_progress: 'indigo', assigned: 'indigo', under_review: 'violet', rescheduled: 'amber', not_applicable: 'gray',
  // leads
  attempting_contact: 'amber', qualified: 'green', nurturing: 'violet', disqualified: 'red', converted: 'indigo',
  // pipeline
  requirement_analysis: 'gray', proposal_preparation: 'blue', proposal_sent: 'indigo', negotiation: 'amber',
  awaiting_acceptance: 'violet', closed_won: 'green', closed_lost: 'red',
  // proposals
  pending_approval: 'amber', approved: 'green', sent: 'indigo', accepted: 'green', revision_requested: 'amber',
  expired: 'red', withdrawn: 'gray',
  // clients
  prospect: 'blue', onboarding: 'violet', at_risk: 'amber',
  // tickets
  awaiting_client: 'amber', resolved: 'green', closed: 'gray',
  // invoices / payments
  issued: 'blue', partially_paid: 'amber', paid: 'green', confirmed: 'green', refunded: 'gray',
  partially_refunded: 'amber', requested: 'amber',
  // priority
  low: 'gray', medium: 'blue', high: 'amber', urgent: 'red', critical: 'red',
  // delivery
  not_sent: 'amber', logged: 'gray', delivered: 'green', renewed: 'violet', terminated: 'red', not_required: 'gray',
}

export function Badge({ tone = 'gray', children, className = '' }) {
  return <span className={`badge ${TONES[tone] || TONES.gray} ${className}`}>{children}</span>
}

export function StatusBadge({ status, label }) {
  if (!status) return <span className="text-meta">—</span>
  return <Badge tone={STATUS_TONE[status] || 'gray'}>{label || labelize(status)}</Badge>
}

export function Card({ title, description, actions, children, className = '', bodyClass = 'card-pad', footer }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-slate-100 px-4 py-3 dark:border-slate-800 sm:px-5">
          <div className="min-w-0">
            {title && <h2 className="h-section">{title}</h2>}
            {description && <p className="text-meta mt-0.5">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
      {footer && <footer className="border-t border-slate-100 px-4 py-3 dark:border-slate-800 sm:px-5">{footer}</footer>}
    </section>
  )
}

export function Skeleton({ className = 'h-4 w-full' }) {
  return <div className={`skeleton ${className}`} />
}

export function SkeletonRows({ rows = 5, cols = 4 }) {
  return (
    <div className="space-y-3 p-4" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-4">
          {Array.from({ length: cols }).map((__, j) => <Skeleton key={j} className={`h-4 ${j === 0 ? 'w-1/3' : 'flex-1'}`} />)}
        </div>
      ))}
    </div>
  )
}

export function EmptyState({ icon: Icon = Inbox, title = 'Nothing here yet', description, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400 dark:bg-slate-800">
        <Icon className="h-5 w-5" />
      </div>
      <p className="text-sm font-medium text-slate-700 dark:text-slate-200">{title}</p>
      {description && <p className="text-meta mt-1 max-w-sm">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center" role="alert">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-red-50 text-danger dark:bg-red-500/10">
        <AlertCircle className="h-5 w-5" />
      </div>
      <p className="text-sm font-medium text-slate-700 dark:text-slate-200">Couldn’t load this data</p>
      <p className="text-meta mt-1 max-w-sm">{message}</p>
      {onRetry && <Button variant="secondary" size="sm" className="mt-4" icon={RefreshCw} onClick={onRetry}>Try again</Button>}
    </div>
  )
}

export function Alert({ tone = 'amber', children, icon: Icon = AlertCircle }) {
  return (
    <div className={`flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm ring-1 ring-inset ${TONES[tone]}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  )
}

export function PageHeader({ title, description, breadcrumbs = [], actions, children }) {
  return (
    <div className="mb-5">
      {breadcrumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="mb-2 flex flex-wrap items-center gap-1 text-xs text-slate-500">
          {breadcrumbs.map((b, i) => (
            <span key={i} className="flex items-center gap-1">
              {i > 0 && <ChevronRight className="h-3 w-3" />}
              {b.to ? <Link to={b.to} className="hover:text-primary-600">{b.label}</Link> : <span className="text-slate-700 dark:text-slate-300">{b.label}</span>}
            </span>
          ))}
        </nav>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h1 className="h-page truncate">{title}</h1>
          {description && <p className="mt-1 text-sm text-ink-muted dark:text-slate-400">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  )
}

export function Tabs({ tabs, value, onChange, className = '' }) {
  return (
    <div className={`flex gap-1 overflow-x-auto border-b border-slate-200 dark:border-slate-800 ${className}`} role="tablist">
      {tabs.map((t) => {
        const key = t.value ?? t
        const active = key === value
        return (
          <button key={key} role="tab" aria-selected={active} onClick={() => onChange(key)}
            className={`-mb-px flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium transition-colors ${active
              ? 'border-primary-600 text-primary-700 dark:text-primary-200'
              : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'}`}>
            {t.label ?? labelize(t)}
            {t.count !== undefined && <span className="chip px-1.5 py-0 text-[10px]">{t.count}</span>}
          </button>
        )
      })}
    </div>
  )
}

export function StatCard({ label, value, hint, icon: Icon, tone = 'indigo', to, loading }) {
  const body = (
    <div className="card card-pad flex h-full items-start justify-between gap-3 transition hover:border-slate-300 dark:hover:border-slate-700">
      <div className="min-w-0">
        <p className="text-meta font-medium">{label}</p>
        {loading ? <Skeleton className="mt-2 h-7 w-20" /> : <p className="mt-1.5 truncate text-2xl font-semibold tracking-tight text-ink dark:text-white">{value}</p>}
        {hint && <p className="text-meta mt-1 truncate">{hint}</p>}
      </div>
      {Icon && (
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset ${TONES[tone]}`}>
          <Icon className="h-4 w-4" />
        </span>
      )}
    </div>
  )
  return to ? <Link to={to} className="block">{body}</Link> : body
}

export function Avatar({ name, size = 'h-8 w-8 text-xs' }) {
  const hue = [...(name || '?')].reduce((a, c) => a + c.charCodeAt(0), 0) % 360
  return (
    <span className={`inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-white ${size}`}
      style={{ background: `linear-gradient(135deg, hsl(${hue} 65% 55%), hsl(${(hue + 40) % 360} 65% 45%))` }}
      aria-hidden>
      {initials(name) || '?'}
    </span>
  )
}

export function Detail({ label, children }) {
  return (
    <div className="min-w-0">
      <dt className="text-meta">{label}</dt>
      <dd className="mt-0.5 break-words text-sm text-slate-800 dark:text-slate-200">{children ?? '—'}</dd>
    </div>
  )
}

export function ProgressBar({ value = 0, tone = 'bg-primary-600' }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
      <div className={`h-full rounded-full ${tone} transition-all`} style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  )
}
