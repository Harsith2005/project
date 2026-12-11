import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Plus, ShieldCheck, TrendingUp, XCircle } from 'lucide-react'
import api from '../../services/api'
import { useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Badge, Button, Card, Detail, PageHeader, ProgressBar, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { Modal } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { PRIORITIES } from '../../components/forms/shared'
import { fmtDate, labelize } from '../../utils/format'

const NEXT = { pending: ['in_progress', 'blocked'], in_progress: ['under_review', 'blocked'], blocked: ['in_progress', 'pending'] }

function WorkDetail({ id, onClose, onChanged }) {
  const { can } = useAuth()
  const { toast } = useUI()
  const { data: w, setData, reload } = useFetch(`/services/${id}`)
  const [mode, setMode] = useState(null)
  if (!w) return null
  const done = (d, msg) => { toast(msg); setData({ ...w, ...d }); onChanged(); setMode(null); reload() }
  return (
    <Modal open onClose={onClose} title={`${w.code} · ${w.title}`} description={`${w.account.name} · ${labelize(w.work_type)}`} size="max-w-2xl">
      <div className="space-y-4">
        <div className="flex flex-wrap gap-2"><StatusBadge status={w.status} /><StatusBadge status={w.priority} />
          {w.is_out_of_scope && <Badge tone="violet">Out of scope · {labelize(w.approval_status)}</Badge>}{w.recurrence !== 'none' && <Badge>Repeats {w.recurrence}</Badge>}</div>
        {w.is_out_of_scope && w.approval_status === 'pending' && <Alert tone="amber">This work is outside the agreed scope and requires approval before execution.</Alert>}
        {w.review_notes && <Alert tone={w.status === 'completed' ? 'green' : 'red'}>Review notes: {w.review_notes}</Alert>}
        <div><div className="mb-1 flex justify-between text-xs"><span>Progress</span><span>{w.progress}%</span></div><ProgressBar value={w.progress} /></div>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Detail label="Assigned to">{w.assigned_to?.full_name}</Detail><Detail label="Start">{fmtDate(w.start_date)}</Detail><Detail label="Due">{fmtDate(w.due_date)}</Detail>
          <div className="col-span-full"><Detail label="Description">{w.description}</Detail></div>
          <div className="col-span-full"><Detail label="Acceptance criteria">{w.acceptance_criteria}</Detail></div>
        </dl>
        <div className="flex flex-wrap gap-2">
          {can('services.manage') && NEXT[w.status] && <Button size="sm" icon={TrendingUp} onClick={() => setMode('progress')}>Update progress</Button>}
          {can('services.approve') && w.status === 'under_review' && <>
            <Button size="sm" variant="success" icon={CheckCircle2} onClick={() => setMode('approve')}>Approve</Button>
            <Button size="sm" variant="secondary" icon={XCircle} onClick={() => setMode('reject')}>Reject with notes</Button></>}
          {can('services.approve') && w.approval_status === 'pending' && <>
            <Button size="sm" variant="success" icon={ShieldCheck} onClick={() => api.post(`/services/${id}/scope-decision`, { approve: true }).then((r) => done(r.data, 'Change request approved'))}>Approve change request</Button>
            <Button size="sm" variant="secondary" onClick={() => setMode('scope_reject')}>Reject change request</Button></>}
        </div>
        <div className="card"><p className="h-section px-5 pt-4">Service history</p><History data={w.history} /></div>
      </div>
      <FormModal open={mode === 'progress'} onClose={() => setMode(null)} title="Progress update" fields={[
        { name: 'status', label: 'Status', type: 'select', options: [w.status, ...(NEXT[w.status] || [])], required: true },
        { name: 'progress', label: 'Progress %', type: 'number', min: 0, max: 100, integer: true },
        { name: 'note', label: 'Update note', type: 'textarea', required: true }]}
        defaultValues={{ status: w.status, progress: w.progress }}
        onSubmit={async (v) => done((await api.post(`/services/${id}/progress`, { ...v, status: v.status === w.status ? null : v.status })).data, 'Progress updated')} />
      <FormModal open={mode === 'approve'} onClose={() => setMode(null)} title="Approve work" submitLabel="Approve" fields={[{ name: 'notes', label: 'Notes (optional)', type: 'textarea' }]}
        onSubmit={async (v) => done((await api.post(`/services/${id}/review`, { approve: true, ...v })).data, 'Work approved and completed')} />
      <FormModal open={mode === 'reject'} onClose={() => setMode(null)} title="Reject work" submitLabel="Return for correction" fields={[{ name: 'notes', label: 'Correction notes', type: 'textarea', required: true }]}
        onSubmit={async (v) => done((await api.post(`/services/${id}/review`, { approve: false, ...v })).data, 'Returned for correction')} />
      <FormModal open={mode === 'scope_reject'} onClose={() => setMode(null)} title="Reject change request" fields={[{ name: 'notes', label: 'Reason', type: 'textarea', required: true }]}
        onSubmit={async (v) => done((await api.post(`/services/${id}/scope-decision`, { approve: false, ...v })).data, 'Change request rejected')} />
    </Modal>
  )
}

export default function Services() {
  const { can } = useAuth()
  const { toast } = useUI()
  const [tab, setTab] = useState('all')
  const { state, update, params } = useListState()
  const query = { ...params, ...(tab === 'mine' ? { mine: true } : tab === 'approval' ? { approval_status: 'pending' } : tab === 'review' ? { status: 'under_review' } : {}) }
  const { data, loading, error, reload } = useFetch('/services', query)
  const [open, setOpen] = useState(false)
  const [current, setCurrent] = useState(null)
  return (
    <div>
      <PageHeader title="Service delivery" description="Delivery work, maintenance schedules and change requests."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Services' }]}
        actions={can('services.manage') && <Button icon={Plus} onClick={() => setOpen(true)}>New work item</Button>} />
      <Tabs className="mb-4" value={tab} onChange={(t) => { setTab(t); update({}) }} tabs={[{ value: 'all', label: 'All work' }, { value: 'mine', label: 'Assigned to me' }, { value: 'review', label: 'Under review' }, { value: 'approval', label: 'Awaiting scope approval' }]} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={['pending', 'in_progress', 'under_review', 'completed', 'blocked']} placeholder="All statuses" />
          <FilterSelect value={state.work_type} onChange={(work_type) => update({ work_type })} options={['delivery', 'maintenance', 'change_request']} placeholder="All types" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => setCurrent(r.id)} sort={state.sort} onSort={(sort) => update({ sort })} columns={[
          { key: 'title', header: 'Work item', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.title}</p><p className="text-meta">{r.code} · {labelize(r.work_type)}{r.is_out_of_scope ? ' · out of scope' : ''}</p></div> },
          { key: 'client', header: 'Client', render: (r) => <Link onClick={(e) => e.stopPropagation()} className="text-primary-600 hover:underline" to={`/companies/${r.account.id}`}>{r.account.name}</Link> },
          { key: 'assigned', header: 'Assigned', render: (r) => r.assigned_to?.full_name || '—' },
          { key: 'due_date', header: 'Due', sortable: true, render: (r) => fmtDate(r.due_date) },
          { key: 'progress', header: 'Progress', render: (r) => <div className="w-24"><ProgressBar value={r.progress} /></div> },
          { key: 'priority', header: 'Priority', sortable: true, render: (r) => <StatusBadge status={r.priority} /> },
          { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New work item" fields={[
        { name: 'title', label: 'Title', required: true, full: true },
        { name: 'account_id', label: 'Client', type: 'account', required: true },
        { name: 'work_type', label: 'Type', type: 'select', required: true, options: ['delivery', 'maintenance', 'change_request'] },
        { name: 'assigned_to_id', label: 'Assign to', type: 'user', roles: ['service_executive', 'org_admin', 'account_manager'] },
        { name: 'priority', label: 'Priority', type: 'select', required: true, options: PRIORITIES },
        { name: 'start_date', label: 'Start date', type: 'date' }, { name: 'due_date', label: 'Due date', type: 'date' },
        { name: 'recurrence', label: 'Maintenance schedule', type: 'select', required: true, options: ['none', 'weekly', 'monthly', 'quarterly'] },
        { name: 'is_out_of_scope', label: 'Outside the agreed scope (requires approval before execution)', type: 'checkbox' },
        { name: 'description', label: 'Description', type: 'textarea' }, { name: 'acceptance_criteria', label: 'Acceptance criteria', type: 'textarea' }]}
        defaultValues={{ work_type: 'delivery', priority: 'medium', recurrence: 'none' }}
        onSubmit={async (v) => { await api.post('/services', v); toast('Work item created'); setOpen(false); reload() }} />
      {current && <WorkDetail id={current} onClose={() => setCurrent(null)} onChanged={reload} />}
    </div>
  )
}
