import { Link } from 'react-router-dom'
import {
  AlarmClock, Building2, CalendarClock, CheckCircle2, CircleDollarSign, Headphones, Receipt, Sparkles, Target, TrendingUp,
  Trophy, XCircle,
} from 'lucide-react'
import { useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { Avatar, Card, EmptyState, ErrorState, PageHeader, Skeleton, StatCard, StatusBadge } from '../../components/common/ui'
import { BarsChart, FunnelViz, TrendChart } from '../../components/charts/Charts'
import { fmtDate, labelize, money, timeAgo } from '../../utils/format'
import { ENTITY_ROUTES } from '../../components/layout/nav'

export default function Dashboard() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useFetch('/dashboard')
  const s = data?.stats || {}
  const c = data?.charts || {}
  const cur = data?.currency || 'USD'
  const hour = new Date().getHours()
  const greet = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  if (error) return <ErrorState message={error} onRetry={reload} />

  const tiles = [
    ['total_leads', 'Total leads', Target, 'indigo', '/leads'],
    ['new_leads', 'New leads (this month)', Sparkles, 'violet', '/leads'],
    ['qualified_leads', 'Qualified leads', CheckCircle2, 'green', '/leads?status=qualified'],
    ['active_opportunities', 'Active opportunities', TrendingUp, 'blue', '/pipeline'],
    ['deals_won', 'Deals won', Trophy, 'green', '/opportunities'],
    ['deals_lost', 'Deals lost', XCircle, 'red', '/opportunities'],
    ['active_clients', 'Active clients', Building2, 'indigo', '/companies'],
    ['pending_follow_ups', 'Pending follow-ups', CalendarClock, 'amber', '/follow-ups'],
    ['overdue_tasks', 'Overdue tasks', AlarmClock, 'red', '/follow-ups?view=overdue'],
    ['monthly_revenue', 'Revenue this month', CircleDollarSign, 'green', '/payments', true],
    ['outstanding_invoices', 'Outstanding invoices', Receipt, 'amber', '/invoices?status=unpaid', true],
    ['open_tickets', 'Open support tickets', Headphones, 'blue', '/support'],
  ].filter(([k]) => loading || k in s)

  return (
    <div className="space-y-5">
      <PageHeader title={`${greet}, ${user?.full_name?.split(' ')[0]}`}
        description={`Here’s what’s happening at ${user?.organization?.name} today.`} breadcrumbs={[{ label: 'Dashboard' }]} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([k, label, icon, tone, to, isMoney]) => (
          <StatCard key={k} label={label} icon={icon} tone={tone} to={to} loading={loading}
            value={isMoney ? money(s[k], cur, { compact: Number(s[k]) > 999999 }) : (s[k] ?? 0).toLocaleString()}
            hint={k === 'outstanding_invoices' && s.outstanding_invoice_count !== undefined ? `${s.outstanding_invoice_count} unpaid invoices` : undefined} />
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        {('revenue_trend' in c || loading) && (
          <Card title="Revenue trend" description="Confirmed payments, last 12 months" className="xl:col-span-2">
            {loading ? <Skeleton className="h-60" /> : <TrendChart data={c.revenue_trend} x="month" money series={[{ key: 'revenue', label: 'Revenue' }]} />}
          </Card>
        )}
        {('lead_conversion' in c || loading) && (
          <Card title="Lead conversion" description="Leads by status">
            {loading ? <Skeleton className="h-60" /> : <FunnelViz data={c.lead_conversion?.filter((r) => r.status !== 'disqualified').map((r) => ({ ...r, label: labelize(r.status) }))} nameKey="label" valueKey="count" />}
          </Card>
        )}
        {('monthly_sales' in c || loading) && (
          <Card title="Monthly sales" description="Closed-won value, last 6 months">
            {loading ? <Skeleton className="h-60" /> : <BarsChart data={c.monthly_sales} x="month" money series={[{ key: 'won', label: 'Won' }]} />}
          </Card>
        )}
        {('pipeline' in c || loading) && (
          <Card title="Sales pipeline" description="Open opportunities by stage" className="xl:col-span-2"
            actions={<Link to="/pipeline" className="text-xs font-medium text-primary-600 hover:underline">Open board</Link>}>
            {loading ? <Skeleton className="h-60" /> : <BarsChart data={c.pipeline} x="stage" layout="vertical" series={[{ key: 'count', label: 'Opportunities' }]} />}
          </Card>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Upcoming follow-ups" description="Next 7 days" bodyClass=""
          actions={<Link to="/follow-ups" className="text-xs font-medium text-primary-600 hover:underline">View all</Link>}>
          {loading ? <div className="p-4"><Skeleton className="h-32" /></div> : !data.upcoming_follow_ups.length
            ? <EmptyState title="No follow-ups this week" icon={CalendarClock} />
            : <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.upcoming_follow_ups.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{t.title}</p>
                    <p className="text-meta">{fmtDate(t.due_date)}{t.due_time ? ` · ${t.due_time.slice(0, 5)}` : ''}{t.assigned_to ? ` · ${t.assigned_to}` : ''}</p>
                  </div>
                  <StatusBadge status={t.priority} />
                </li>
              ))}
            </ul>}
        </Card>
        <Card title="Recent activity" bodyClass="">
          {loading ? <div className="p-4"><Skeleton className="h-32" /></div> : !data.recent_activities.length
            ? <EmptyState title="No activity yet" />
            : <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.recent_activities.map((a) => {
                const fn = ENTITY_ROUTES[a.entity_type]
                const body = (
                  <div className="flex gap-3 px-4 py-3">
                    <Avatar name={a.user} size="h-7 w-7 text-[10px]" />
                    <div className="min-w-0">
                      <p className="line-clamp-2 text-sm"><span className="font-medium">{a.user}</span> <span className="text-slate-600 dark:text-slate-300">{a.summary}</span></p>
                      <p className="text-meta">{timeAgo(a.created_at)}</p>
                    </div>
                  </div>
                )
                return <li key={a.id}>{fn && a.entity_id ? <Link to={fn(a.entity_id)} className="block hover:bg-slate-50 dark:hover:bg-slate-800/50">{body}</Link> : body}</li>
              })}
            </ul>}
        </Card>
        <div className="space-y-4">
          <Card title="Notifications" bodyClass="" actions={<Link to="/notifications" className="text-xs font-medium text-primary-600 hover:underline">All</Link>}>
            {loading ? <div className="p-4"><Skeleton className="h-24" /></div> : !data.recent_notifications.length
              ? <EmptyState title="No notifications" />
              : <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.recent_notifications.slice(0, 4).map((n) => (
                  <li key={n.id} className="px-4 py-2.5">
                    <p className={`text-sm ${n.is_read ? 'text-slate-600 dark:text-slate-300' : 'font-medium'}`}>{n.title}</p>
                    <p className="text-meta line-clamp-1">{n.message}</p>
                  </li>
                ))}
              </ul>}
          </Card>
          {data?.team_performance?.length > 0 && (
            <Card title="Team performance" description="Last 90 days" bodyClass="">
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.team_performance.map((r) => (
                  <li key={r.employee} className="flex items-center gap-3 px-4 py-2.5">
                    <Avatar name={r.employee} size="h-7 w-7 text-[10px]" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{r.employee}</p>
                      <p className="text-meta">{r.deals_won} won · {r.open_deals} open · {r.win_rate}% win rate</p>
                    </div>
                    <span className="text-sm font-semibold">{money(r.won_value, cur, { compact: true })}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
