import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { CheckCircle2, Rocket } from 'lucide-react'
import api from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { Alert, Badge, Button, Card, ErrorState, PageHeader, ProgressBar, SkeletonRows, StatusBadge } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { FormModal } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { fmtDate, fmtDateTime, todayISO } from '../../utils/format'

export function OnboardingList() {
  const navigate = useNavigate()
  const { state, update, params } = useListState({ status: 'in_progress' })
  const { data, loading, error, reload } = useFetch('/onboarding', params)
  return (
    <div>
      <PageHeader title="Client onboarding" description="Created automatically when a deal is closed won."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Onboarding' }]} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} placeholder="Search client…" />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={['in_progress', 'completed']} placeholder="All" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => navigate(`/onboarding/${r.id}`)} columns={[
          { key: 'client', header: 'Client', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.account.name}</p><p className="text-meta">{r.code}</p></div> },
          { key: 'owner', header: 'Owner', render: (r) => r.owner?.full_name || '—' },
          { key: 'progress', header: 'Progress', render: (r) => <div className="flex w-40 items-center gap-2"><ProgressBar value={r.progress} tone={r.progress === 100 ? 'bg-success' : 'bg-primary-600'} /><span className="text-xs">{r.progress}%</span></div> },
          { key: 'remaining', header: 'Mandatory left', render: (r) => (r.mandatory_remaining ? <Badge tone="amber">{r.mandatory_remaining} remaining</Badge> : <Badge tone="green">Done</Badge>) },
          { key: 'blocked', header: 'Blocked', render: (r) => (r.blocked ? <Badge tone="red">{r.blocked}</Badge> : '—') },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'created_at', header: 'Started', render: (r) => fmtDate(r.created_at) },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
    </div>
  )
}

export function OnboardingDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { run, busy } = useAction()
  const { data: c, loading, error, reload, setData } = useFetch(`/onboarding/${id}`)
  const [edit, setEdit] = useState(null)
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !c) return <div className="card"><SkeletonRows rows={8} /></div>
  const editable = can('onboarding.manage') && c.status === 'in_progress'
  const patch = (actId, body, msg) => run(() => api.patch(`/onboarding/${id}/activities/${actId}`, body).then((r) => r.data), msg).then((d) => setData({ ...c, ...d })).catch(() => {})
  return (
    <div className="space-y-4">
      <PageHeader title={`Onboarding · ${c.account.name}`} description={`${c.code} · started ${fmtDate(c.created_at)}`}
        breadcrumbs={[{ label: 'Onboarding', to: '/onboarding' }, { label: c.code }]}
        actions={<>
          <Link to={`/companies/${c.account.id}`} className="btn-secondary">Open client</Link>
          {editable && <Button variant="success" icon={Rocket} loading={busy} onClick={() => run(() => api.post(`/onboarding/${id}/complete`).then((r) => r.data), 'Onboarding completed — client is now active').then((d) => setData({ ...c, ...d })).catch(() => {})}>Complete onboarding</Button>}
        </>} />
      <div className="card card-pad flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex-1"><div className="mb-1 flex justify-between text-sm"><span className="font-medium">Progress</span><span>{c.progress}%</span></div><ProgressBar value={c.progress} tone={c.progress === 100 ? 'bg-success' : 'bg-primary-600'} /></div>
        <StatusBadge status={c.status} />
      </div>
      {c.status === 'in_progress' && c.mandatory_remaining > 0 && <Alert tone="amber">{c.mandatory_remaining} mandatory activit{c.mandatory_remaining === 1 ? 'y' : 'ies'} must be completed before onboarding can be closed.</Alert>}
      {c.status === 'completed' && <Alert tone="green" icon={CheckCircle2}>Completed on {fmtDateTime(c.completed_at)}.</Alert>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Onboarding checklist" bodyClass="" className="lg:col-span-2">
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {c.activities.map((a) => {
              const overdue = a.due_date && a.due_date < todayISO() && !['completed', 'not_applicable'].includes(a.status)
              return (
                <li key={a.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center">
                  <button disabled={!editable || busy} onClick={() => patch(a.id, { status: a.status === 'completed' ? 'in_progress' : 'completed' }, a.status === 'completed' ? 'Reopened' : 'Activity completed')}
                    aria-label={`Toggle ${a.name}`}
                    className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${a.status === 'completed' ? 'border-success bg-success text-white' : 'border-slate-300 dark:border-slate-600'}`}>
                    {a.status === 'completed' && <CheckCircle2 className="h-3.5 w-3.5" />}
                  </button>
                  <div className="min-w-0 flex-1">
                    <p className={`text-sm font-medium ${a.status === 'completed' ? 'text-slate-400 line-through' : ''}`}>{a.name} {!a.is_mandatory && <Badge>Optional</Badge>}</p>
                    <p className="text-meta">{a.responsible?.full_name || 'Unassigned'} · due <span className={overdue ? 'font-medium text-danger' : ''}>{fmtDate(a.due_date)}</span>{a.completed_at ? ` · completed ${fmtDateTime(a.completed_at)}` : ''}</p>
                    {a.comments && <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">“{a.comments}”</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={a.status} />
                    {editable && <Button size="sm" variant="ghost" onClick={() => setEdit(a)}>Update</Button>}
                  </div>
                </li>
              )
            })}
          </ul>
        </Card>
        <Card title="Activity" bodyClass=""><History data={c.history} /></Card>
      </div>
      <FormModal open={!!edit} onClose={() => setEdit(null)} title={edit?.name || ''} fields={[
        { name: 'status', label: 'Status', type: 'select', required: true, options: ['pending', 'in_progress', 'completed', 'blocked', ...(edit && !edit.is_mandatory ? ['not_applicable'] : [])] },
        { name: 'due_date', label: 'Due date', type: 'date' },
        { name: 'responsible_id', label: 'Responsible employee', type: 'user', full: true },
        { name: 'comments', label: 'Comments', type: 'textarea', help: 'Required when blocked' }]}
        defaultValues={edit ? { status: edit.status, due_date: edit.due_date || '', responsible_id: edit.responsible?.id ?? '', comments: edit.comments || '' } : {}}
        onSubmit={async (v) => { const { data } = await api.patch(`/onboarding/${id}/activities/${edit.id}`, v); setData({ ...c, ...data }); setEdit(null) }} />
    </div>
  )
}
