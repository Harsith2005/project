import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { AlertTriangle, ArrowUpCircle, CheckCircle2, Lock, Paperclip, Plus, RotateCcw, Send, UserCog } from 'lucide-react'
import api, { download, errorMessage } from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Avatar, Badge, Button, Card, Detail, ErrorState, PageHeader, SkeletonRows, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { ConfirmDialog } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { fmtDate, fmtDateTime, minutesLabel, timeAgo } from '../../utils/format'

export function SlaPill({ sla, status }) {
  if (['resolved', 'closed'].includes(status)) return sla.resolution_breached ? <Badge tone="red">SLA breached</Badge> : <Badge tone="green">Within SLA</Badge>
  if (sla.response_breached || sla.resolution_breached) return <Badge tone="red"><AlertTriangle className="h-3 w-3" />Breached</Badge>
  const mins = sla.response_minutes_left ?? sla.resolution_minutes_left
  return <Badge tone={mins !== null && mins < 60 ? 'amber' : 'gray'}>{sla.response_minutes_left !== null ? 'Response ' : 'Resolve '}{minutesLabel(mins)}</Badge>
}

export function TicketsList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const { toast } = useUI()
  const [params, setParams] = useSearchParams()
  const [tab, setTab] = useState('active')
  const { state, update, params: q } = useListState()
  const query = { ...q, ...(tab === 'mine' ? { mine: true, status: 'active' } : tab === 'breached' ? { breached: true, status: 'active' } : tab === 'active' ? { status: state.status || 'active' } : {}) }
  const { data, loading, error, reload } = useFetch('/tickets', query)
  const [open, setOpen] = useState(false)
  useEffect(() => { if (params.get('new') === '1') { setOpen(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])
  return (
    <div>
      <PageHeader title="Support tickets" description="SLA targets use your organization’s business hours." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Support' }]}
        actions={can('tickets.manage') && <Button icon={Plus} onClick={() => setOpen(true)}>New ticket</Button>} />
      <Tabs className="mb-4" value={tab} onChange={(t) => { setTab(t); update({}) }} tabs={[{ value: 'active', label: 'Active' }, { value: 'mine', label: 'Assigned to me' }, { value: 'breached', label: 'SLA breached' }, { value: 'all', label: 'All tickets' }]} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.priority} onChange={(priority) => update({ priority })} options={['critical', 'high', 'medium', 'low']} placeholder="All priorities" />
          {tab === 'all' && <FilterSelect value={state.status} onChange={(status) => update({ status })} options={['open', 'assigned', 'in_progress', 'awaiting_client', 'resolved', 'closed']} placeholder="All statuses" />}
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => navigate(`/support/${r.id}`)} sort={state.sort} onSort={(sort) => update({ sort })} columns={[
          { key: 'subject', header: 'Ticket', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.subject}</p><p className="text-meta">{r.code} · {r.account.name}</p></div> },
          { key: 'priority', header: 'Priority', sortable: true, render: (r) => <StatusBadge status={r.priority} /> },
          { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
          { key: 'sla', header: 'SLA', render: (r) => <SlaPill sla={r.sla} status={r.status} /> },
          { key: 'assigned', header: 'Assignee', render: (r) => r.assigned_to?.full_name || <Badge tone="amber">Unassigned</Badge> },
          { key: 'created_at', header: 'Created', sortable: true, render: (r) => timeAgo(r.created_at) },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New support ticket" description="Automatically assigned to the support executive with the lightest workload."
        fields={[{ name: 'account_id', label: 'Client', type: 'account', required: true }, { name: 'priority', label: 'Priority', type: 'select', required: true, options: ['critical', 'high', 'medium', 'low'] },
          { name: 'subject', label: 'Subject', required: true, full: true }, { name: 'description', label: 'Description', type: 'textarea', required: true, rows: 5 }]}
        defaultValues={{ priority: 'medium' }}
        onSubmit={async (v) => { const { data: t } = await api.post('/tickets', v); toast(`Ticket ${t.code} created`); navigate(`/support/${t.id}`) }} />
    </div>
  )
}

export function TicketDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: t, loading, error, reload, setData } = useFetch(`/tickets/${id}`)
  const [reply, setReply] = useState('')
  const [internal, setInternal] = useState(false)
  const [modal, setModal] = useState(null)
  const [tab, setTab] = useState('conversation')
  const fileRef = useRef(null)
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !t) return <div className="card"><SkeletonRows rows={8} /></div>
  const merge = (d) => setData({ ...t, ...d })
  const open = !['resolved', 'closed'].includes(t.status)
  const send = async (e) => {
    e.preventDefault()
    if (!reply.trim()) return
    const d = await run(() => api.post(`/tickets/${id}/messages`, { body: reply, is_internal: internal }).then((r) => r.data), internal ? 'Internal note added' : 'Reply sent').catch(() => null)
    if (d) { merge(d); setReply('') }
  }
  const upload = async (file) => {
    if (!file) return
    const fd = new FormData()
    fd.append('entity_type', 'ticket'); fd.append('entity_id', id); fd.append('is_internal', internal); fd.append('file', file)
    try { await api.post('/attachments', fd); toast('Attachment uploaded'); reload() } catch (err) { toast(errorMessage(err), 'error') } finally { fileRef.current.value = '' }
  }
  return (
    <div className="space-y-4">
      <PageHeader title={t.subject} description={`${t.code} · ${t.account.name} · opened ${fmtDateTime(t.created_at)}`}
        breadcrumbs={[{ label: 'Support', to: '/support' }, { label: t.code }]}
        actions={<>
          {can('tickets.assign') && open && <Button variant="secondary" icon={UserCog} onClick={() => setModal('assign')}>Assign</Button>}
          {can('tickets.manage') && open && <Button variant="secondary" icon={ArrowUpCircle} onClick={() => setModal('escalate')}>Escalate</Button>}
          {can('tickets.manage') && open && t.status !== 'awaiting_client' && <Button variant="secondary" loading={busy} onClick={() => run(() => api.post(`/tickets/${id}/status`, { status: 'awaiting_client' }).then((r) => r.data), 'Waiting for client').then(merge)}>Awaiting client</Button>}
          {can('tickets.manage') && open && <Button variant="success" icon={CheckCircle2} onClick={() => setModal('resolve')}>Resolve</Button>}
          {can('tickets.manage') && t.status === 'resolved' && <Button variant="secondary" loading={busy} onClick={() => run(() => api.post(`/tickets/${id}/status`, { status: 'closed' }).then((r) => r.data), 'Ticket closed').then(merge)}>Close</Button>}
          {can('tickets.manage') && !open && <Button variant="secondary" icon={RotateCcw} onClick={() => setModal('reopen')}>Reopen</Button>}
        </>} />
      {(t.sla.response_breached || t.sla.resolution_breached) && <Alert tone="red">SLA breached{t.sla.response_breached ? ' · first response' : ''}{t.sla.resolution_breached ? ' · resolution' : ''}. Escalation level {t.escalation_level}.</Alert>}
      {t.resolution_notes && !open && <Alert tone="green" icon={CheckCircle2}>Resolution: {t.resolution_notes}</Alert>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card bodyClass="">
            <Tabs className="px-3 pt-1" value={tab} onChange={setTab} tabs={[{ value: 'conversation', label: 'Conversation' }, { value: 'history', label: 'History' }]} />
            {tab === 'history' ? <History data={t.history} /> : (
              <div className="space-y-4 p-5">
                <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800/50"><p className="text-meta mb-1">Original request</p><p className="whitespace-pre-line text-sm">{t.description}</p></div>
                {t.messages.map((m) => (
                  <div key={m.id} className={`flex gap-3 ${m.from_client ? '' : 'flex-row-reverse'}`}>
                    <Avatar name={m.author} size="h-8 w-8 text-[10px]" />
                    <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${m.is_internal ? 'border border-dashed border-amber-300 bg-amber-50 dark:border-amber-500/40 dark:bg-amber-500/10' : m.from_client ? 'bg-slate-100 dark:bg-slate-800' : 'bg-primary-600 text-white'}`}>
                      <p className="whitespace-pre-line">{m.body}</p>
                      <p className={`mt-1 text-[11px] ${m.from_client || m.is_internal ? 'text-slate-500' : 'text-primary-100'}`}>{m.is_internal && <><Lock className="mr-0.5 inline h-3 w-3" />Internal · </>}{m.author} · {timeAgo(m.created_at)}</p>
                    </div>
                  </div>
                ))}
                {can('tickets.manage') && t.status !== 'closed' && (
                  <form onSubmit={send} className="rounded-xl border border-slate-200 p-2 dark:border-slate-700">
                    <textarea className="w-full resize-none border-0 bg-transparent p-2 text-sm focus:outline-none" rows={3} value={reply} onChange={(e) => setReply(e.target.value)}
                      placeholder={internal ? 'Internal note — never visible to the client…' : 'Write a reply to the client…'} aria-label="Reply" />
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-3">
                        {can('comms.internal') && <label className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} className="h-3.5 w-3.5 rounded border-slate-300 text-amber-500" />Internal note</label>}
                        <button type="button" className="flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800" onClick={() => fileRef.current?.click()}><Paperclip className="h-3.5 w-3.5" />Attach</button>
                        <input ref={fileRef} type="file" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
                      </div>
                      <Button size="sm" type="submit" icon={Send} loading={busy} variant={internal ? 'secondary' : 'primary'}>{internal ? 'Add note' : 'Send reply'}</Button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Details">
            <dl className="grid grid-cols-2 gap-4">
              <Detail label="Status"><StatusBadge status={t.status} /></Detail>
              <Detail label="Priority"><StatusBadge status={t.priority} /></Detail>
              <Detail label="Client"><Link className="text-primary-600 hover:underline" to={`/companies/${t.account.id}`}>{t.account.name}</Link></Detail>
              <Detail label="Assignee">{t.assigned_to?.full_name || 'Unassigned'}</Detail>
              <Detail label="Escalation">{t.escalation_level ? `Level ${t.escalation_level}` : 'None'}</Detail>
              <Detail label="Reopened">{t.reopen_count}×</Detail>
            </dl>
          </Card>
          <Card title="SLA">
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between"><dt className="text-meta">First response due</dt><dd>{fmtDateTime(t.sla.response_due_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-meta">First response</dt><dd>{t.first_response_at ? fmtDateTime(t.first_response_at) : minutesLabel(t.sla.response_minutes_left)}</dd></div>
              <div className="flex justify-between"><dt className="text-meta">Resolution due</dt><dd>{fmtDateTime(t.sla.resolution_due_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-meta">Status</dt><dd><SlaPill sla={t.sla} status={t.status} /></dd></div>
            </dl>
          </Card>
          <Card title="Attachments" bodyClass="">
            {t.attachments.length ? <ul className="divide-y divide-slate-100 dark:divide-slate-800">{t.attachments.map((a) => (
              <li key={a.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <button className="truncate text-primary-600 hover:underline" onClick={() => download(`/attachments/${a.id}/download`, a.filename)}>{a.filename}</button>
                <span className="text-meta">{a.is_internal ? 'internal · ' : ''}{(a.size_bytes / 1024).toFixed(0)} KB</span>
              </li>))}</ul> : <p className="text-meta p-4">No attachments.</p>}
          </Card>
          <p className="text-meta">Created {fmtDate(t.created_at)}</p>
        </div>
      </div>
      <FormModal open={modal === 'resolve'} onClose={() => setModal(null)} title="Resolve ticket" submitLabel="Resolve" fields={[{ name: 'resolution_notes', label: 'Resolution notes', type: 'textarea', required: true }]}
        onSubmit={async (v) => { merge((await api.post(`/tickets/${id}/status`, { status: 'resolved', ...v })).data); toast('Ticket resolved'); setModal(null) }} />
      <FormModal open={modal === 'assign'} onClose={() => setModal(null)} title="Assign ticket" fields={[{ name: 'user_id', label: 'Support executive', type: 'user', roles: ['support_executive', 'org_admin'], required: true, full: true }]}
        onSubmit={async (v) => { merge((await api.post(`/tickets/${id}/assign`, v)).data); toast('Ticket assigned'); setModal(null) }} />
      <ConfirmDialog open={modal === 'escalate'} onClose={() => setModal(null)} title="Escalate ticket" reasonLabel="Reason for escalation" reasonRequired confirmLabel="Escalate" busy={busy}
        message="Raises the priority one level and notifies admins and management."
        onConfirm={(reason) => run(() => api.post(`/tickets/${id}/escalate`, { reason }).then((r) => r.data), 'Ticket escalated').then((d) => { merge(d); setModal(null) })} />
      <ConfirmDialog open={modal === 'reopen'} onClose={() => setModal(null)} title="Reopen ticket" reasonLabel="Why is it being reopened?" reasonRequired confirmLabel="Reopen" busy={busy}
        onConfirm={(reason) => run(() => api.post(`/tickets/${id}/reopen`, { reason }).then((r) => r.data), 'Ticket reopened').then((d) => { merge(d); setModal(null) })} />
    </div>
  )
}
