import { CalendarCheck, FileText, Headphones, Lock, Mail, MessageCircle, Phone, Receipt, Users, Wallet, Zap } from 'lucide-react'
import { Badge, EmptyState, SkeletonRows, StatusBadge } from './ui'
import { fmtDateTime, labelize, timeAgo } from '../../utils/format'

const ICONS = {
  email: Mail, call: Phone, meeting: Users, note: Lock, client_message: MessageCircle, task: CalendarCheck,
  ticket: Headphones, invoice: Receipt, payment: Wallet, activity: Zap, communication: MessageCircle, document: FileText,
}

/** Unified chronological feed. item: { id, type, title, body, at, by, internal, status } */
export function Timeline({ items = [], loading }) {
  if (loading && !items.length) return <SkeletonRows rows={4} cols={2} />
  if (!items.length) return <EmptyState title="No activity yet" description="Calls, emails, notes and updates will appear here." />
  return (
    <ol className="relative space-y-0 px-5 py-4">
      {items.map((it, i) => {
        const Icon = ICONS[it.type] || Zap
        return (
          <li key={`${it.type}-${it.id ?? i}`} className="relative flex gap-3 pb-5 last:pb-0">
            {i < items.length - 1 && <span className="absolute left-[15px] top-8 h-[calc(100%-1.75rem)] w-px bg-slate-200 dark:bg-slate-800" aria-hidden />}
            <span className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ring-4 ring-white dark:ring-slate-900 ${it.internal ? 'bg-amber-50 text-amber-600 dark:bg-amber-500/10' : 'bg-primary-50 text-primary-600 dark:bg-primary-500/10 dark:text-primary-200'}`}>
              <Icon className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0 flex-1 pt-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm font-medium text-slate-800 dark:text-slate-100">{it.title}</p>
                {it.internal && <Badge tone="amber">Internal</Badge>}
                {it.status && !['logged', 'completed'].includes(it.status) && <StatusBadge status={it.status} />}
              </div>
              {it.body && <p className="mt-1 whitespace-pre-line break-words text-sm text-slate-600 dark:text-slate-300">{it.body}</p>}
              <p className="text-meta mt-1" title={fmtDateTime(it.at)}>{labelize(it.subtype || it.type)} · {timeAgo(it.at)}{it.by ? ` · ${it.by}` : ''}</p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

/** Audit history list (from /…/history endpoints). */
export function History({ data, loading }) {
  return <Timeline loading={loading} items={(data || []).map((h) => ({ id: h.id, type: 'activity', subtype: h.action.split('.').pop(), title: h.summary, at: h.created_at, by: h.user }))} />
}
