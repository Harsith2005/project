import { useState } from 'react'
import { Download } from 'lucide-react'
import { download } from '../../services/api'
import { useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Button, Card, ErrorState, PageHeader, Skeleton, StatCard } from '../../components/common/ui'
import { DataTable } from '../../components/common/DataTable'
import { BarsChart, DonutChart, FunnelViz, TrendChart } from '../../components/charts/Charts'
import { addDaysISO, labelize, money, todayISO } from '../../utils/format'

// How each report is visualised
const VIZ = {
  'lead-generation': { kind: 'bars', x: 'month', series: [['total', 'Leads'], ['converted', 'Converted']] },
  'lead-source': { kind: 'bars', x: 'source', series: [['leads', 'Leads'], ['converted', 'Converted']] },
  'lead-conversion': { kind: 'funnel', name: 'stage', value: 'count' },
  'sales-performance': { kind: 'bars', x: 'employee', series: [['won_value', 'Won value']], money: true, layout: 'vertical' },
  pipeline: { kind: 'bars', x: 'stage', series: [['value', 'Value'], ['weighted', 'Weighted']], money: true },
  revenue: { kind: 'trend', x: 'month', series: [['invoiced', 'Invoiced'], ['collected', 'Collected']], money: true },
  'employee-performance': { kind: 'bars', x: 'employee', series: [['deals_won', 'Deals won'], ['tasks_completed', 'Tasks completed']], layout: 'vertical' },
  'client-acquisition': { kind: 'bars', x: 'month', series: [['new_clients', 'New clients']] },
  'customer-retention': { kind: 'donut', name: 'name', value: 'value' },
  invoices: { kind: 'bars', x: 'status', series: [['total', 'Total'], ['outstanding', 'Outstanding']], money: true },
  payments: { kind: 'bars', x: 'method', series: [['amount', 'Amount']], money: true },
  'outstanding-balance': { kind: 'bars', x: 'bucket', series: [['amount', 'Outstanding']], money: true },
  'support-tickets': { kind: 'bars', x: 'priority', series: [['open', 'Open'], ['resolved', 'Resolved']], stacked: true },
  'sla-compliance': { kind: 'bars', x: 'priority', series: [['response_compliance', 'Response %'], ['resolution_compliance', 'Resolution %']] },
}
const STATUS_OPTIONS = {
  'lead-generation': ['new', 'assigned', 'attempting_contact', 'qualified', 'nurturing', 'converted', 'disqualified'],
  invoices: ['issued', 'partially_paid', 'paid', 'overdue', 'cancelled'],
  payments: ['pending', 'confirmed', 'failed', 'refunded'],
  'support-tickets': ['open', 'assigned', 'in_progress', 'awaiting_client', 'resolved', 'closed'],
}
const MONEYISH = /(value|amount|total|outstanding|collected|invoiced|pipeline|weighted)$/

function Viz({ report }) {
  const v = VIZ[report.key]
  const rows = (report.chart || []).map((r) => ({ ...r, ...(r.stage && report.key === 'lead-conversion' ? { stage: labelize(r.stage) } : {}), ...(r.source ? { source: labelize(r.source) } : {}), ...(r.status ? { status: labelize(r.status) } : {}) }))
  if (!rows.length) return <p className="text-meta py-16 text-center">No data for the selected filters.</p>
  if (v.kind === 'trend') return <TrendChart data={rows} x={v.x} money={v.money} height={300} series={v.series.map(([key, label]) => ({ key, label }))} />
  if (v.kind === 'funnel') return <FunnelViz data={rows} nameKey={v.name} valueKey={v.value} height={300} />
  if (v.kind === 'donut') return <DonutChart data={rows} nameKey={v.name} valueKey={v.value} height={300} />
  return <BarsChart data={rows} x={v.x} money={v.money} layout={v.layout} stacked={v.stacked} height={Math.max(300, v.layout === 'vertical' ? rows.length * 36 : 300)} series={v.series.map(([key, label]) => ({ key, label }))} />
}

export default function Reports() {
  const { can } = useAuth()
  const { toast } = useUI()
  const catalogue = useFetch('/reports')
  const teams = useFetch('/reports/teams')
  const people = useFetch('/users', { employees_only: true })
  const [key, setKey] = useState('revenue')
  const [f, setF] = useState({ date_from: addDaysISO(-365), date_to: todayISO() })
  const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v))
  const { data, loading, error, reload } = useFetch(`/reports/${key}`, params)
  const columns = data?.rows?.[0] ? Object.keys(data.rows[0]).map((k) => ({
    key: k, header: labelize(k),
    render: (r) => (typeof r[k] === 'string' && MONEYISH.test(k) && !Number.isNaN(Number(r[k])) ? money(r[k]) : typeof r[k] === 'boolean' ? (r[k] ? 'Yes' : 'No') : r[k] === null ? '—' : String(r[k]).replace(/_/g, ' ')),
  })) : []
  return (
    <div>
      <PageHeader title="Reports & analytics" description="Every figure is calculated live from your records." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Reports' }]}
        actions={can('reports.export') && <Button variant="secondary" icon={Download} onClick={() => download(`/reports/${key}/export`, null, params).catch(() => toast('Export failed', 'error'))}>Export CSV</Button>} />
      <div className="grid gap-4 lg:grid-cols-[230px_1fr]">
        <Card bodyClass="p-1.5" className="h-fit">
          <nav aria-label="Reports">
            {(catalogue.data || []).map((r) => (
              <button key={r.key} onClick={() => setKey(r.key)} className={`block w-full rounded-lg px-3 py-2 text-left text-sm ${key === r.key ? 'bg-primary-50 font-medium text-primary-700 dark:bg-primary-500/10 dark:text-primary-200' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}>{r.title}</button>
            ))}
          </nav>
        </Card>
        <div className="min-w-0 space-y-4">
          <div className="card flex flex-wrap items-end gap-3 p-3">
            <div><label className="label" htmlFor="rf">From</label><input id="rf" type="date" className="input" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} /></div>
            <div><label className="label" htmlFor="rt">To</label><input id="rt" type="date" className="input" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} /></div>
            <div><label className="label" htmlFor="re">Employee</label>
              <select id="re" className="input w-48" value={f.employee_id || ''} onChange={(e) => setF({ ...f, employee_id: e.target.value })}>
                <option value="">All employees</option>{(people.data || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
              </select></div>
            <div><label className="label" htmlFor="rteam">Team</label>
              <select id="rteam" className="input w-40" value={f.team || ''} onChange={(e) => setF({ ...f, team: e.target.value })}>
                <option value="">All teams</option>{(teams.data || []).map((t) => <option key={t} value={t}>{t}</option>)}
              </select></div>
            {STATUS_OPTIONS[key] && <div><label className="label" htmlFor="rs">Status</label>
              <select id="rs" className="input w-44" value={f.status || ''} onChange={(e) => setF({ ...f, status: e.target.value })}>
                <option value="">All statuses</option>{STATUS_OPTIONS[key].map((s) => <option key={s} value={s}>{labelize(s)}</option>)}
              </select></div>}
          </div>
          {error ? <ErrorState message={error} onRetry={reload} /> : (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                {loading && !data ? [1, 2].map((i) => <Skeleton key={i} className="h-20" />) : Object.entries(data?.summary || {}).map(([k, v]) => (
                  <StatCard key={k} label={labelize(k)} value={typeof v === 'string' && MONEYISH.test(k) ? money(v, undefined, { compact: Number(v) > 999999 }) : `${v}${/rate|compliance/.test(k) ? '%' : ''}`} />
                ))}
              </div>
              <Card title={data?.title || '…'}>{loading && !data ? <Skeleton className="h-72" /> : data && <Viz report={data} />}</Card>
              <Card title="Data" bodyClass=""><DataTable data={data?.rows} loading={loading} columns={columns} rowKey="__none" /></Card>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
