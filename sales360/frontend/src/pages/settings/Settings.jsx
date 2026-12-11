import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Building2, CheckCircle2, CreditCard, KeyRound, Play, PlugZap, ScrollText, Timer, UserRound } from 'lucide-react'
import api, { errorMessage } from '../../services/api'
import { useAction, useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Badge, Button, Card, PageHeader, StatusBadge } from '../../components/common/ui'
import { DataTable, Pagination, SearchInput } from '../../components/common/DataTable'
import { FormField } from '../../components/forms/FormModal'
import { fmtDate, fmtDateTime, labelize } from '../../utils/format'

function SettingsForm({ fields, defaults, onSubmit, submitLabel = 'Save changes', disabled }) {
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm({ defaultValues: defaults })
  const [err, setErr] = useState(null)
  const key = JSON.stringify(defaults)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reset(defaults) }, [key])
  return (
    <form noValidate onSubmit={handleSubmit(async (v) => { setErr(null); try { await onSubmit(v) } catch (e) { setErr(errorMessage(e)) } })} className="space-y-4">
      {err && <Alert tone="red">{err}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">{fields.map((f) => <FormField key={f.name} field={{ ...f, disabled }} register={register} errors={errors} />)}</div>
      {!disabled && <div className="flex justify-end"><Button type="submit" loading={isSubmitting}>{submitLabel}</Button></div>}
    </form>
  )
}

function Profile() {
  const { user, reload } = useAuth()
  const { toast, setTheme } = useUI()
  return (
    <div className="space-y-4">
      <Card title="Your profile">
        <SettingsForm defaults={{ full_name: user.full_name, phone: user.phone || '', job_title: user.job_title || '', theme: user.theme }}
          fields={[{ name: 'full_name', label: 'Full name', required: true }, { name: 'job_title', label: 'Job title' }, { name: 'phone', label: 'Phone' },
            { name: 'theme', label: 'Default theme', type: 'select', options: ['light', 'dark'], required: true }]}
          onSubmit={async (v) => { await api.patch('/auth/me', v); setTheme(v.theme); await reload(); toast('Profile updated') }} />
      </Card>
      <Card title="Change password">
        <SettingsForm defaults={{}} submitLabel="Update password"
          fields={[{ name: 'current_password', label: 'Current password', type: 'password', required: true, full: true },
            { name: 'new_password', label: 'New password', type: 'password', required: true, help: '8+ characters with a letter and a number' }]}
          onSubmit={async (v) => { await api.post('/auth/change-password', v); toast('Password changed') }} />
      </Card>
    </div>
  )
}

function Organization() {
  const { can } = useAuth()
  const { toast } = useUI()
  const { data, reload } = useFetch('/settings/organization')
  const sla = useFetch('/settings/sla')
  if (!data) return null
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  return (
    <div className="space-y-4">
      <Card title="Organization profile" description={`Workspace ID ${data.slug}`}>
        <SettingsForm disabled={!can('org.manage')} defaults={{ ...data, default_tax_rate: Number(data.default_tax_rate) }}
          fields={[{ name: 'name', label: 'Organization name', required: true }, { name: 'industry', label: 'Industry' },
            { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Phone' }, { name: 'address', label: 'Address (shown on PDFs)', type: 'textarea' },
            { name: 'currency', label: 'Currency', required: true }, { name: 'default_tax_rate', label: 'Default tax %', type: 'number', step: '0.01' },
            { name: 'invoice_due_days', label: 'Invoice due (days)', type: 'number', integer: true }, { name: 'proposal_validity_days', label: 'Proposal validity (days)', type: 'number', integer: true },
            { name: 'lead_auto_assign', label: 'Automatically assign new leads to the sales executive with the lightest workload', type: 'checkbox' }]}
          onSubmit={async (v) => { await api.patch('/settings/organization', { ...v, default_tax_rate: v.default_tax_rate === '' ? null : v.default_tax_rate }); toast('Organization updated'); reload() }} />
      </Card>
      <Card title="Business hours" description="Used to calculate support SLA deadlines (business-hour SLAs).">
        <SettingsForm disabled={!can('org.manage')} defaults={{ timezone: data.timezone, business_day_start: data.business_day_start, business_day_end: data.business_day_end, working_days: data.working_days }}
          fields={[{ name: 'timezone', label: 'Timezone (IANA, e.g. Asia/Kolkata)', required: true }, { name: 'working_days', label: 'Working days (0=Mon … 6=Sun)', required: true, help: `Currently: ${data.working_days.split(',').map((d) => days[d]).join(', ')}` },
            { name: 'business_day_start', label: 'Day starts', type: 'time', required: true }, { name: 'business_day_end', label: 'Day ends', type: 'time', required: true }]}
          onSubmit={async (v) => { await api.patch('/settings/organization', v); toast('Business hours updated'); reload() }} />
      </Card>
      <Card title="SLA targets" description="Business hours" bodyClass="">
        <DataTable data={sla.data} rowKey="priority" columns={[{ key: 'priority', header: 'Priority', render: (r) => <StatusBadge status={r.priority} /> }, { key: 'response_hours', header: 'First response', render: (r) => `${r.response_hours} h` }, { key: 'resolution_hours', header: 'Resolution', render: (r) => `${r.resolution_hours} h` }]} />
      </Card>
    </div>
  )
}

function Subscription() {
  const { can } = useAuth()
  const { run, busy } = useAction()
  const { data, reload } = useFetch('/settings/subscription')
  if (!data) return null
  return (
    <div className="space-y-4">
      {data.billing_note && <Alert tone="amber">{data.billing_note}</Alert>}
      <div className="card card-pad flex flex-wrap items-center gap-6">
        <div><p className="text-meta">Current plan</p><p className="text-xl font-semibold">{data.plan_label}</p></div>
        <div><p className="text-meta">Status</p><StatusBadge status={data.status === 'trialing' ? 'pending' : 'active'} label={labelize(data.status)} /></div>
        <div><p className="text-meta">Seats</p><p className="font-medium">{data.seats_used} / {data.seats}</p></div>
        <div><p className="text-meta">{data.status === 'trialing' ? 'Trial ends' : 'Renews'}</p><p className="font-medium">{fmtDate(data.trial_ends_at && data.status === 'trialing' ? data.trial_ends_at : data.current_period_end)}</p></div>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        {data.plans.map((p) => (
          <div key={p.key} className={`card card-pad ${data.plan === p.key ? 'ring-2 ring-primary-600' : ''}`}>
            <p className="font-semibold">{p.label}</p>
            <p className="mt-1 text-2xl font-semibold">${p.price_month}<span className="text-sm font-normal text-slate-500">/mo</span></p>
            <p className="text-meta mt-1">Up to {p.seats} active users</p>
            {data.plan === p.key ? <Badge tone="indigo" className="mt-4">Current plan</Badge>
              : can('subscription.manage') && <Button className="mt-4 w-full" variant="secondary" loading={busy} onClick={() => run(() => api.post('/settings/subscription', { plan: p.key }), `Switched to ${p.label}`).then(reload).catch(() => {})}>Switch to {p.label}</Button>}
          </div>
        ))}
      </div>
    </div>
  )
}

function Integrations() {
  const { data } = useFetch('/settings/integrations')
  if (!data) return null
  const Row = ({ title, live, name, help }) => (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4 last:border-0 dark:border-slate-800">
      <div><p className="font-medium">{title}</p><p className="text-meta mt-0.5 max-w-xl">{help}</p></div>
      <Badge tone={live ? 'green' : 'amber'}>{live ? `Live · ${name}` : 'Development mode'}</Badge>
    </div>
  )
  return (
    <Card title="Integrations" description="Configured on the server via environment variables (.env)." bodyClass="">
      <Row title="Email delivery" live={data.email_live} name={data.email_provider} help="Set EMAIL_PROVIDER=smtp and SMTP_* variables. In development mode emails are logged and marked “not sent” — the app never claims a delivery that didn’t happen." />
      <Row title="Online payments" live={data.payment_live} name={data.payment_provider} help="Set PAYMENT_PROVIDER and PAYMENT_WEBHOOK_SECRET to accept signed provider callbacks at /api/payments/webhook/{provider}. Without it, payments are confirmed manually after reconciliation." />
    </Card>
  )
}

function AuditLog() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const { data, loading } = useFetch('/settings/audit-logs', { page, search: search || undefined })
  return (
    <Card bodyClass="">
      <div className="border-b border-slate-100 p-3 dark:border-slate-800"><SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1) }} placeholder="Search audit log…" /></div>
      <DataTable data={data} loading={loading} columns={[
        { key: 'created_at', header: 'When', render: (r) => fmtDateTime(r.created_at) }, { key: 'user', header: 'User' },
        { key: 'action', header: 'Action', render: (r) => <span className="font-mono text-xs">{r.action}</span> }, { key: 'summary', header: 'Summary' },
        { key: 'ip_address', header: 'IP' }]} />
      <Pagination data={data} onPage={setPage} />
    </Card>
  )
}

function Jobs() {
  const { run, busy } = useAction()
  const [result, setResult] = useState(null)
  return (
    <Card title="Background jobs" description="Run automatically every few minutes on the server. Trigger manually for demos.">
      <ul className="mb-4 list-inside list-disc space-y-1 text-sm text-slate-600 dark:text-slate-300">
        <li>Follow-ups: mark overdue, send reminders for the next 24 hours</li><li>Proposals: expire past their validity date</li>
        <li>Support: detect SLA breaches and auto-escalate</li><li>Invoices: mark overdue and generate payment reminders</li>
        <li>Renewals: tasks at 60/30/15/7 days, renewal opportunities, contract expiry</li><li>Clients: recalculate health scores</li>
      </ul>
      <Button icon={Play} loading={busy} onClick={() => run(() => api.post('/settings/jobs/run').then((r) => r.data), 'Jobs completed').then((d) => setResult(d.result))}>Run now</Button>
      {result && <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">{Object.entries(result).map(([k, v]) => <div key={k} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60"><p className="text-lg font-semibold">{v}</p><p className="text-meta">{labelize(k)}</p></div>)}</div>}
    </Card>
  )
}

function Workspaces() {
  const { can, switchOrg } = useAuth()
  const { toast } = useUI()
  const all = useFetch('/organizations', null, { enabled: can('platform.admin') })
  return (
    <div className="space-y-4">
      <Card title="Create another workspace" description="You become the administrator. Data is fully isolated between workspaces.">
        <SettingsForm defaults={{ currency: 'USD', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' }} submitLabel="Create workspace"
          fields={[{ name: 'name', label: 'Name', required: true }, { name: 'industry', label: 'Industry' }, { name: 'timezone', label: 'Timezone', required: true }, { name: 'currency', label: 'Currency', required: true }]}
          onSubmit={async (v) => { const { data } = await api.post('/organizations', v); toast('Workspace created'); switchOrg(data.organization.id) }} />
      </Card>
      {can('platform.admin') && (
        <Card title="All organizations (platform admin)" bodyClass="">
          <DataTable data={all.data} loading={all.loading} columns={[
            { key: 'name', header: 'Organization', render: (r) => <span className="font-medium">{r.name}</span> }, { key: 'members', header: 'Members' },
            { key: 'plan', header: 'Plan' }, { key: 'created_at', header: 'Created', render: (r) => fmtDate(r.created_at) },
            { key: 'is_active', header: 'Status', render: (r) => <StatusBadge status={r.is_active ? 'active' : 'inactive'} /> },
            { key: 'x', header: '', render: (r) => <Button size="sm" variant="secondary" onClick={() => api.post(`/organizations/${r.id}/status?active=${!r.is_active}`).then(all.reload).catch((e) => toast(errorMessage(e), 'error'))}>{r.is_active ? 'Suspend' : 'Activate'}</Button> }]} />
        </Card>
      )}
    </div>
  )
}

export default function Settings() {
  const { can } = useAuth()
  const sections = [
    { key: 'profile', label: 'Profile', icon: UserRound, el: <Profile /> },
    ...(can('users.view') ? [{ key: 'org', label: 'Organization & SLA', icon: Building2, el: <Organization /> }, { key: 'subscription', label: 'Subscription', icon: CreditCard, el: <Subscription /> }, { key: 'integrations', label: 'Integrations', icon: PlugZap, el: <Integrations /> }] : []),
    ...(can('audit.view') ? [{ key: 'audit', label: 'Audit log', icon: ScrollText, el: <AuditLog /> }] : []),
    ...(can('org.manage') ? [{ key: 'jobs', label: 'System jobs', icon: Timer, el: <Jobs /> }] : []),
    { key: 'workspaces', label: 'Workspaces', icon: KeyRound, el: <Workspaces /> },
  ]
  const [active, setActive] = useState('profile')
  const current = sections.find((s) => s.key === active) || sections[0]
  return (
    <div>
      <PageHeader title="Settings" breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Settings' }]} />
      <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
        <nav className="card h-fit p-1.5" aria-label="Settings sections">
          {sections.map((s) => (
            <button key={s.key} onClick={() => setActive(s.key)} className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ${active === s.key ? 'bg-primary-50 font-medium text-primary-700 dark:bg-primary-500/10 dark:text-primary-200' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}>
              <s.icon className="h-4 w-4" />{s.label}{active === s.key && <CheckCircle2 className="ml-auto h-3.5 w-3.5 opacity-0" />}
            </button>
          ))}
        </nav>
        <div className="min-w-0">{current.el}</div>
      </div>
    </div>
  )
}
