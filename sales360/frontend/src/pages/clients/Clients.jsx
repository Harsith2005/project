import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { CalendarPlus, FileUp, HeartPulse, LogOut, MessageSquarePlus, Pencil, Plus, RefreshCcw, Trash2 } from 'lucide-react'
import api, { download, errorMessage } from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Badge, Button, Card, Detail, EmptyState, ErrorState, PageHeader, ProgressBar, SkeletonRows, StatCard, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { ConfirmDialog } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { CommunicationModal, TaskModal } from '../../components/forms/shared'
import { Timeline } from '../../components/common/Timeline'
import { TrendChart } from '../../components/charts/Charts'
import { addDaysISO, fmtDate, labelize, money, todayISO } from '../../utils/format'

const ACCOUNT_STATUSES = ['prospect', 'onboarding', 'active', 'at_risk', 'inactive']
const accountFields = (edit) => [
  { name: 'name', label: 'Individual / company name', required: true },
  { name: 'account_type', label: 'Type', type: 'select', required: true, options: ['company', 'individual'] },
  { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Phone' },
  { name: 'website', label: 'Website' }, { name: 'industry', label: 'Industry' },
  { name: 'account_manager_id', label: 'Account manager', type: 'user', roles: ['account_manager', 'sales_manager', 'org_admin', 'sales_executive'] },
  { name: 'tax_id', label: 'Tax ID / GSTIN' },
  { name: 'billing_address', label: 'Billing address', type: 'textarea', rows: 2 },
  { name: 'billing_city', label: 'City' }, { name: 'billing_state', label: 'State' },
  { name: 'billing_postal_code', label: 'Postal code' }, { name: 'billing_country', label: 'Country' },
  ...(edit ? [{ name: 'status', label: 'Status', type: 'select', required: true, options: ACCOUNT_STATUSES.filter((s) => s !== 'inactive') },
    { name: 'health_score', label: 'Health score (0-100)', type: 'number', min: 0, max: 100, integer: true }] : []),
  { name: 'notes', label: 'Notes', type: 'textarea' },
]
const contactFields = (withAccount) => [
  { name: 'first_name', label: 'First name', required: true }, { name: 'last_name', label: 'Last name' },
  { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Phone' },
  { name: 'job_title', label: 'Job title' },
  ...(withAccount ? [{ name: 'account_id', label: 'Company', type: 'account' }] : []),
  { name: 'is_primary', label: 'Primary contact for this company', type: 'checkbox' },
  { name: 'notes', label: 'Notes', type: 'textarea' },
]

function Health({ score }) {
  const tone = score >= 70 ? 'bg-success' : score >= 50 ? 'bg-warning' : 'bg-danger'
  return <div className="flex w-28 items-center gap-2"><ProgressBar value={score} tone={tone} /><span className="text-xs text-slate-500">{score}</span></div>
}

export function CompaniesList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const { toast } = useUI()
  const [params, setParams] = useSearchParams()
  const { state, update, params: q } = useListState()
  const { data, loading, error, reload } = useFetch('/clients', q)
  const [open, setOpen] = useState(false)
  useEffect(() => { if (params.get('new') === '1') { setOpen(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])
  return (
    <div>
      <PageHeader title="Companies" description="Client accounts across their lifecycle — prospect, onboarding, active, at risk and inactive."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Companies' }]}
        actions={<>
          <Link to="/renewals" className="btn-secondary"><RefreshCcw className="h-4 w-4" />Contracts & renewals</Link>
          {can('clients.manage') && <Button icon={Plus} onClick={() => setOpen(true)}>New client</Button>}
        </>} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={ACCOUNT_STATUSES} placeholder="All statuses" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} sort={state.sort} onSort={(sort) => update({ sort })}
          onRowClick={(r) => navigate(`/companies/${r.id}`)} columns={[
            { key: 'name', header: 'Client', sortable: true, render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.name}</p><p className="text-meta">{r.code} · {r.industry || labelize(r.account_type)}</p></div> },
            { key: 'contact', header: 'Contact', render: (r) => <div className="text-xs"><p>{r.email || '—'}</p><p className="text-slate-500">{r.phone}</p></div> },
            { key: 'am', header: 'Account manager', render: (r) => r.account_manager?.full_name || '—' },
            { key: 'health_score', header: 'Health', sortable: true, render: (r) => <Health score={r.health_score} /> },
            { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
          ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New client" fields={accountFields(false)} defaultValues={{ account_type: 'company' }}
        onSubmit={async (v) => { const { data: a } = await api.post('/clients', v); toast(`Client ${a.code} created`); navigate(`/companies/${a.id}`) }} />
    </div>
  )
}

export function ContactsList() {
  const { can } = useAuth()
  const { toast } = useUI()
  const { state, update, params } = useListState()
  const { data, loading, error, reload } = useFetch('/clients/contacts', params)
  const [edit, setEdit] = useState(null)
  return (
    <div>
      <PageHeader title="Contacts" description="People you work with at client companies." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Contacts' }]}
        actions={can('clients.manage') && <Button icon={Plus} onClick={() => setEdit({})}>New contact</Button>} />
      <Card bodyClass="">
        <Toolbar><SearchInput value={state.search} onChange={(search) => update({ search })} /></Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={can('clients.manage') ? setEdit : undefined} columns={[
          { key: 'name', header: 'Name', render: (r) => <div className="flex items-center gap-2"><span className="font-medium text-slate-900 dark:text-slate-100">{r.first_name} {r.last_name}</span>{r.is_primary && <Badge tone="indigo">Primary</Badge>}</div> },
          { key: 'job_title', header: 'Title' },
          { key: 'company', header: 'Company', render: (r) => (r.account ? <Link onClick={(e) => e.stopPropagation()} className="text-primary-600 hover:underline" to={`/companies/${r.account.id}`}>{r.account.name}</Link> : '—') },
          { key: 'email', header: 'Email' }, { key: 'phone', header: 'Phone' },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? 'Edit contact' : 'New contact'} fields={contactFields(true)}
        defaultValues={edit ? { ...edit, account_id: edit.account_id ?? '' } : {}}
        onSubmit={async (v) => {
          if (edit.id) await api.patch(`/clients/contacts/${edit.id}`, v); else await api.post('/clients/contacts', v)
          toast('Contact saved'); setEdit(null); reload()
        }} />
    </div>
  )
}

function RelatedTable({ aid, kind, columns, onRowClick, empty }) {
  const { data, loading, error, reload } = useFetch(`/clients/${aid}/related/${kind}`)
  return <DataTable data={data} loading={loading} error={error} onRetry={reload} columns={columns} onRowClick={onRowClick} empty={empty && <EmptyState title={empty} />} />
}

function Documents({ aid }) {
  const { can } = useAuth()
  const { toast } = useUI()
  const ref = useRef(null)
  const { data, loading, reload } = useFetch('/attachments', { entity_type: 'account', entity_id: aid })
  const [busy, setBusy] = useState(false)
  const upload = async (file) => {
    if (!file) return
    const fd = new FormData()
    fd.append('entity_type', 'account'); fd.append('entity_id', aid); fd.append('file', file)
    setBusy(true)
    try { await api.post('/attachments', fd); toast('Document uploaded'); reload() } catch (e) { toast(errorMessage(e), 'error') } finally { setBusy(false); ref.current.value = '' }
  }
  return (
    <div>
      {can('clients.manage') && (
        <div className="flex items-center justify-between border-b border-slate-100 p-3 dark:border-slate-800">
          <p className="text-meta">PDF, images, DOCX, XLSX, CSV, TXT · max 10 MB</p>
          <Button size="sm" variant="secondary" icon={FileUp} loading={busy} onClick={() => ref.current?.click()}>Upload</Button>
          <input ref={ref} type="file" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
        </div>
      )}
      <DataTable data={data} loading={loading} empty={<EmptyState title="No documents" />} columns={[
        { key: 'filename', header: 'File', render: (r) => <button className="text-primary-600 hover:underline" onClick={() => download(`/attachments/${r.id}/download`, r.filename)}>{r.filename}</button> },
        { key: 'size', header: 'Size', render: (r) => `${(r.size_bytes / 1024).toFixed(1)} KB` },
        { key: 'created_at', header: 'Uploaded', render: (r) => fmtDate(r.created_at) },
      ]} />
    </div>
  )
}

export function CompanyDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: a, loading, error, reload, setData } = useFetch(`/clients/${id}`)
  const summary = useFetch(`/clients/${id}/summary`)
  const contacts = useFetch('/clients/contacts', { account_id: id, page_size: 100 })
  const [tab, setTab] = useState('overview')
  const [modal, setModal] = useState(null)
  const [contact, setContact] = useState(null)
  const timeline = useFetch(`/clients/${id}/timeline`, null, { enabled: tab === 'timeline' })
  const contracts = useFetch(`/clients/${id}/related/contracts`)
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !a) return <div className="card"><SkeletonRows rows={8} /></div>
  const s = summary.data || {}
  const cur = undefined
  const tabs = [
    { value: 'overview', label: 'Overview' }, { value: 'contacts', label: 'Contacts', count: contacts.data?.total },
    { value: 'opportunities', label: 'Opportunities' }, { value: 'communications', label: 'Communication' },
    { value: 'services', label: 'Services' },
    ...(can('invoices.view') ? [{ value: 'invoices', label: 'Invoices' }] : []),
    ...(can('payments.view') ? [{ value: 'payments', label: 'Payments' }] : []),
    ...(can('tickets.view') ? [{ value: 'tickets', label: 'Support' }] : []),
    { value: 'documents', label: 'Documents' }, { value: 'timeline', label: 'Activity timeline' },
  ]
  return (
    <div className="space-y-4">
      <PageHeader title={a.name} description={`${a.code} · ${a.industry || labelize(a.account_type)}`} breadcrumbs={[{ label: 'Companies', to: '/companies' }, { label: a.code }]}
        actions={<>
          {can('comms.create') && <Button variant="secondary" icon={MessageSquarePlus} onClick={() => setModal('comm')}>Log activity</Button>}
          {can('tasks.manage') && <Button variant="secondary" icon={CalendarPlus} onClick={() => setModal('task')}>Follow-up</Button>}
          {can('clients.manage') && <Button variant="secondary" icon={HeartPulse} loading={busy} onClick={() => run(() => api.post(`/clients/${id}/health/refresh`), 'Health score recalculated').then(() => reload())}>Recalculate health</Button>}
          {can('clients.manage') && <Button variant="secondary" icon={Pencil} onClick={() => setModal('edit')}>Edit</Button>}
          {can('contracts.manage') && a.status !== 'inactive' && <Button variant="ghost" className="text-danger" icon={LogOut} onClick={() => setModal('offboard')}>Offboard</Button>}
        </>} />
      <div className="flex flex-wrap items-center gap-3"><StatusBadge status={a.status} /><span className="text-meta">Health</span><Health score={a.health_score} />{a.account_manager && <span className="text-meta">Account manager: <b className="text-slate-700 dark:text-slate-200">{a.account_manager.full_name}</b></span>}</div>
      {a.offboarded_at && <Alert tone="red">Offboarded on {fmtDate(a.offboarded_at)}: {a.offboarding_reason}</Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Lifetime billed" value={money(s.lifetime_billed, cur)} loading={summary.loading} />
        <StatCard label="Revenue collected" value={money(s.lifetime_paid, cur)} loading={summary.loading} tone="green" />
        <StatCard label="Outstanding balance" value={money(s.outstanding_balance, cur)} loading={summary.loading} tone={Number(s.outstanding_balance) > 0 ? 'amber' : 'green'} />
        <StatCard label="Open tickets" value={s.open_tickets ?? 0} loading={summary.loading} tone="blue" />
      </div>
      <Card bodyClass="">
        <Tabs className="px-3 pt-1" value={tab} onChange={setTab} tabs={tabs} />
        {tab === 'overview' && (
          <div className="grid gap-6 p-5 lg:grid-cols-3">
            <dl className="grid grid-cols-2 gap-4 lg:col-span-1">
              <Detail label="Email">{a.email}</Detail><Detail label="Phone">{a.phone}</Detail>
              <Detail label="Website">{a.website}</Detail><Detail label="Tax ID">{a.tax_id}</Detail>
              <div className="col-span-2"><Detail label="Billing address">{[a.billing_address, a.billing_city, a.billing_state, a.billing_postal_code, a.billing_country].filter(Boolean).join(', ') || '—'}</Detail></div>
              <div className="col-span-2"><Detail label="Notes">{a.notes}</Detail></div>
            </dl>
            <div className="lg:col-span-2">
              <p className="h-section mb-2">Revenue history</p>
              {s.revenue_history?.length ? <TrendChart data={s.revenue_history} x="month" money height={180} series={[{ key: 'amount', label: 'Collected' }]} /> : <p className="text-meta py-8 text-center">No payments yet.</p>}
              <p className="h-section mb-2 mt-4">Contracts</p>
              <DataTable data={contracts.data} loading={contracts.loading} empty={<p className="text-meta py-4">No contracts.</p>} columns={[
                { key: 'code', header: 'Contract', render: (r) => <span><b>{r.code}</b> · {r.title}</span> },
                { key: 'period', header: 'Period', render: (r) => `${fmtDate(r.start_date)} – ${fmtDate(r.end_date)}` },
                { key: 'value', header: 'Value', render: (r) => money(r.value, r.currency) },
                { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
              ]} />
            </div>
          </div>
        )}
        {tab === 'contacts' && (
          <>
            {can('clients.manage') && <div className="flex justify-end border-b border-slate-100 p-3 dark:border-slate-800"><Button size="sm" icon={Plus} onClick={() => setContact({})}>Add contact</Button></div>}
            <DataTable data={contacts.data} loading={contacts.loading} onRowClick={can('clients.manage') ? setContact : undefined} empty={<EmptyState title="No contacts" />} columns={[
              { key: 'name', header: 'Name', render: (r) => <span className="font-medium">{r.first_name} {r.last_name} {r.is_primary && <Badge tone="indigo">Primary</Badge>}</span> },
              { key: 'job_title', header: 'Title' }, { key: 'email', header: 'Email' }, { key: 'phone', header: 'Phone' },
              ...(can('clients.manage') ? [{ key: 'x', header: '', render: (r) => <button className="icon-btn h-7 w-7" aria-label="Delete contact" onClick={(e) => { e.stopPropagation(); run(() => api.delete(`/clients/contacts/${r.id}`), 'Contact deleted').then(contacts.reload) }}><Trash2 className="h-3.5 w-3.5" /></button> }] : []),
            ]} />
          </>
        )}
        {tab === 'opportunities' && <RelatedTable aid={id} kind="opportunities" empty="No opportunities" onRowClick={(r) => navigate(`/opportunities/${r.id}`)} columns={[
          { key: 'name', header: 'Opportunity', render: (r) => <span className="font-medium">{r.name}</span> }, { key: 'stage', header: 'Stage', render: (r) => <StatusBadge status={r.stage} /> },
          { key: 'value', header: 'Value', render: (r) => money(r.final_value || r.value, r.currency) }, { key: 'owner', header: 'Owner', render: (r) => r.owner?.full_name }]} />}
        {tab === 'communications' && <RelatedTable aid={id} kind="communications" empty="No communication logged" columns={[
          { key: 'occurred_at', header: 'When', render: (r) => fmtDate(r.occurred_at) }, { key: 'channel', header: 'Channel', render: (r) => <span>{labelize(r.channel)} {r.is_internal && <Badge tone="amber">Internal</Badge>}</span> },
          { key: 'subject', header: 'Subject / summary', render: (r) => <div className="max-w-md"><p className="font-medium">{r.subject}</p><p className="text-meta line-clamp-1">{r.body}</p></div> },
          { key: 'delivery_status', header: 'Delivery', render: (r) => <StatusBadge status={r.delivery_status} /> }]} />}
        {tab === 'services' && <RelatedTable aid={id} kind="services" empty="No service work" columns={[
          { key: 'title', header: 'Work', render: (r) => <span><b>{r.code}</b> · {r.title}</span> }, { key: 'work_type', header: 'Type', render: (r) => labelize(r.work_type) },
          { key: 'due_date', header: 'Due', render: (r) => fmtDate(r.due_date) }, { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}
        {tab === 'invoices' && <RelatedTable aid={id} kind="invoices" empty="No invoices" onRowClick={(r) => navigate(`/invoices/${r.id}`)} columns={[
          { key: 'n', header: 'Invoice', render: (r) => r.invoice_number || r.code }, { key: 'invoice_date', header: 'Date', render: (r) => fmtDate(r.invoice_date) },
          { key: 'total', header: 'Total', render: (r) => money(r.total, r.currency) }, { key: 'outstanding', header: 'Outstanding', render: (r) => money(r.outstanding, r.currency) },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}
        {tab === 'payments' && <RelatedTable aid={id} kind="payments" empty="No payments" columns={[
          { key: 'code', header: 'Payment' }, { key: 'payment_date', header: 'Date', render: (r) => fmtDate(r.payment_date) },
          { key: 'amount', header: 'Amount', render: (r) => money(r.amount, r.currency) }, { key: 'method', header: 'Method', render: (r) => labelize(r.method) },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}
        {tab === 'tickets' && <RelatedTable aid={id} kind="tickets" empty="No support tickets" onRowClick={(r) => navigate(`/support/${r.id}`)} columns={[
          { key: 'subject', header: 'Ticket', render: (r) => <span><b>{r.code}</b> · {r.subject}</span> }, { key: 'priority', header: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
          { key: 'created_at', header: 'Created', render: (r) => fmtDate(r.created_at) }, { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}
        {tab === 'documents' && <Documents aid={id} />}
        {tab === 'timeline' && <Timeline loading={timeline.loading} items={(timeline.data?.events || []).map((e, i) => ({ ...e, id: i }))} />}
      </Card>

      <FormModal open={modal === 'edit'} onClose={() => setModal(null)} title="Edit client" fields={accountFields(true)}
        defaultValues={{ ...a, account_manager_id: a.account_manager?.id ?? '' }}
        onSubmit={async (v) => { const { data } = await api.patch(`/clients/${id}`, v); setData(data); toast('Client updated'); setModal(null) }} />
      <FormModal open={!!contact} onClose={() => setContact(null)} title={contact?.id ? 'Edit contact' : 'Add contact'} fields={contactFields(false)} defaultValues={contact || {}}
        onSubmit={async (v) => {
          if (contact.id) await api.patch(`/clients/contacts/${contact.id}`, v); else await api.post('/clients/contacts', { ...v, account_id: Number(id) })
          toast('Contact saved'); setContact(null); contacts.reload()
        }} />
      <ConfirmDialog open={modal === 'offboard'} onClose={() => setModal(null)} title={`Offboard ${a.name}?`} tone="danger" confirmLabel="Offboard client" busy={busy}
        message="Active contracts are terminated, open follow-ups cancelled and the client becomes inactive. History is preserved."
        reasonLabel="Reason (e.g. contract expired without renewal, client requested termination)" reasonRequired
        onConfirm={(reason) => run(() => api.post(`/clients/${id}/offboard`, { reason }).then((r) => r.data), 'Client offboarded').then((d) => { setData(d); setModal(null) })} />
      <TaskModal open={modal === 'task'} onClose={() => setModal(null)} link={{ account_id: a.id }} />
      <CommunicationModal open={modal === 'comm'} onClose={() => setModal(null)} link={{ account_id: a.id }} defaultRecipient={a.email} onSaved={() => timeline.reload()} />
    </div>
  )
}

export function Renewals() {
  const { can } = useAuth()
  const { toast } = useUI()
  const navigate = useNavigate()
  const { run } = useAction()
  const { state, update, params } = useListState({ status: 'active', sort: 'end_date' })
  const [window_, setWindow] = useState('60')
  const { data, loading, error, reload } = useFetch('/clients/contracts', { ...params, ...(window_ ? { expiring_within_days: window_ } : {}) })
  const [open, setOpen] = useState(false)
  const days = (d) => Math.round((new Date(`${d}T00:00:00`) - new Date(`${todayISO()}T00:00:00`)) / 86400000)
  return (
    <div>
      <PageHeader title="Contracts & renewals" description="Renewal activities are generated automatically 60, 30, 15 and 7 days before expiry."
        breadcrumbs={[{ label: 'Companies', to: '/companies' }, { label: 'Renewals' }]}
        actions={can('contracts.manage') && <Button icon={Plus} onClick={() => setOpen(true)}>New contract</Button>} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={['active', 'renewed', 'expired', 'terminated']} placeholder="All statuses" />
          <FilterSelect value={window_} onChange={(v) => setWindow(v || '')} options={[{ value: '7', label: 'Expiring ≤ 7 days' }, { value: '30', label: 'Expiring ≤ 30 days' }, { value: '60', label: 'Expiring ≤ 60 days' }, { value: '365', label: 'Expiring ≤ 1 year' }]} placeholder="Any expiry" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} columns={[
          { key: 'code', header: 'Contract', render: (r) => <div><p className="font-medium">{r.title}</p><p className="text-meta">{r.code}</p></div> },
          { key: 'client', header: 'Client', render: (r) => <Link className="text-primary-600 hover:underline" to={`/companies/${r.account.id}`}>{r.account.name}</Link> },
          { key: 'end_date', header: 'Ends', render: (r) => { const d = days(r.end_date); return <span>{fmtDate(r.end_date)} {r.status === 'active' && <Badge tone={d <= 15 ? 'red' : d <= 30 ? 'amber' : 'gray'}>{d < 0 ? 'expired' : `${d}d`}</Badge>}</span> } },
          { key: 'value', header: 'Value', render: (r) => money(r.value, r.currency) },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'renewal', header: 'Renewal', render: (r) => (r.renewal_opportunity_id
            ? <Link className="text-primary-600 hover:underline" to={`/opportunities/${r.renewal_opportunity_id}`}>Renewal opportunity</Link>
            : r.status === 'active' && can('contracts.manage')
              ? <Button size="sm" variant="secondary" onClick={() => run(() => api.post(`/clients/contracts/${r.id}/renewal-opportunity`).then((x) => x.data), 'Renewal opportunity created').then((o) => navigate(`/opportunities/${o.id}`))}>Start renewal</Button>
              : '—') },
        ]} empty={<EmptyState title="No contracts match" />} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New contract" fields={[
        { name: 'account_id', label: 'Client', type: 'account', required: true, full: true }, { name: 'title', label: 'Title', required: true, full: true },
        { name: 'start_date', label: 'Start date', type: 'date', required: true }, { name: 'end_date', label: 'End date', type: 'date', required: true },
        { name: 'value', label: 'Contract value', type: 'money', required: true }, { name: 'currency', label: 'Currency', placeholder: 'Org default' },
        { name: 'scope', label: 'Scope', type: 'textarea' }]}
        defaultValues={{ start_date: todayISO(), end_date: addDaysISO(365) }}
        onSubmit={async (v) => { await api.post('/clients/contracts', v); toast('Contract created'); setOpen(false); reload() }} />
    </div>
  )
}
