import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowRightLeft, CalendarPlus, MessageSquarePlus, Pencil, Trash2, UserCheck, Wand2 } from 'lucide-react'
import api from '../../services/api'
import { useAction, useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Button, Card, Detail, EmptyState, ErrorState, PageHeader, SkeletonRows, StatusBadge, Tabs } from '../../components/common/ui'
import { ConfirmDialog } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { CommunicationModal, TaskModal } from '../../components/forms/shared'
import { History, Timeline } from '../../components/common/Timeline'
import { addDaysISO, fmtDate, fmtDateTime, labelize, money } from '../../utils/format'
import { leadFields } from './LeadsList'

const NEXT = {
  new: ['attempting_contact', 'qualified', 'nurturing', 'disqualified'],
  assigned: ['attempting_contact', 'qualified', 'nurturing', 'disqualified'],
  attempting_contact: ['qualified', 'nurturing', 'disqualified'],
  qualified: ['attempting_contact', 'nurturing', 'disqualified'],
  nurturing: ['attempting_contact', 'qualified', 'disqualified'],
  disqualified: ['nurturing'],
  converted: [],
}

export default function LeadDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can, canAll } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: lead, loading, error, reload, setData } = useFetch(`/leads/${id}`)
  const related = useFetch(`/leads/${id}/related`)
  const hist = useFetch(`/leads/${id}/history`)
  const [modal, setModal] = useState(null)
  const [tab, setTab] = useState('activity')

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !lead) return <div className="card"><SkeletonRows rows={8} /></div>
  const refresh = (d) => { if (d) setData(d); hist.reload(); related.reload() }
  const editable = lead.status !== 'converted'

  const setStatus = async (status, reason) => {
    const d = await run(() => api.post(`/leads/${id}/status`, { status, reason }).then((r) => r.data), `Status changed to ${labelize(status)}`)
    refresh(d)
    setModal(null)
  }

  return (
    <div className="space-y-4">
      <PageHeader title={lead.name} description={`${lead.code} · ${lead.company_name || labelize(lead.customer_type)}`}
        breadcrumbs={[{ label: 'Leads', to: '/leads' }, { label: lead.code }]}
        actions={<>
          {can('comms.create') && <Button variant="secondary" icon={MessageSquarePlus} onClick={() => setModal('comm')}>Log activity</Button>}
          {can('tasks.manage') && editable && <Button variant="secondary" icon={CalendarPlus} onClick={() => setModal('task')}>Follow-up</Button>}
          {can('leads.update') && editable && <Button variant="secondary" icon={Pencil} onClick={() => setModal('edit')}>Edit</Button>}
          {canAll('leads.update', 'opps.manage') && lead.status === 'qualified' && <Button icon={ArrowRightLeft} onClick={() => setModal('convert')}>Convert to opportunity</Button>}
        </>} />

      {lead.status === 'converted' && (
        <Alert tone="indigo">Converted on {fmtDate(lead.converted_at)}. {lead.converted_opportunity_id && <Link className="font-medium underline" to={`/opportunities/${lead.converted_opportunity_id}`}>Open opportunity</Link>}{lead.converted_account_id && <> · <Link className="font-medium underline" to={`/companies/${lead.converted_account_id}`}>Open client</Link></>}</Alert>
      )}
      {lead.status === 'disqualified' && <Alert tone="red">Disqualified: {lead.disqualification_reason}</Alert>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-1">
          <Card title="Lead details">
            <dl className="grid grid-cols-2 gap-4">
              <Detail label="Status"><StatusBadge status={lead.status} /></Detail>
              <Detail label="Priority"><StatusBadge status={lead.priority} /></Detail>
              <Detail label="Email">{lead.email ? <a className="text-primary-600 hover:underline" href={`mailto:${lead.email}`}>{lead.email}</a> : '—'}</Detail>
              <Detail label="Phone">{lead.phone || '—'}</Detail>
              <Detail label="Source">{labelize(lead.source)}</Detail>
              <Detail label="Customer type">{labelize(lead.customer_type)}</Detail>
              <Detail label="Interested service">{lead.interested_service || '—'}</Detail>
              <Detail label="Estimated budget">{lead.estimated_budget ? money(lead.estimated_budget) : '—'}</Detail>
              <Detail label="Assigned to">{lead.assigned_to?.full_name || 'Unassigned'}</Detail>
              <Detail label="Created">{fmtDateTime(lead.created_at)}</Detail>
            </dl>
            {lead.requirement && <div className="mt-4 border-t border-slate-100 pt-4 dark:border-slate-800"><p className="text-meta mb-1">Requirement</p><p className="whitespace-pre-line text-sm">{lead.requirement}</p></div>}
          </Card>
          {editable && (can('leads.update') || can('leads.assign')) && (
            <Card title="Actions">
              <div className="flex flex-wrap gap-2">
                {can('leads.update') && NEXT[lead.status].map((s) => (
                  <Button key={s} size="sm" variant={s === 'disqualified' ? 'ghost' : 'secondary'} className={s === 'disqualified' ? 'text-danger' : ''}
                    onClick={() => (s === 'disqualified' ? setModal('disqualify') : setStatus(s))} disabled={busy}>
                    Mark {labelize(s).toLowerCase()}
                  </Button>
                ))}
              </div>
              {can('leads.assign') && (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                  <Button size="sm" variant="secondary" icon={UserCheck} onClick={() => setModal('assign')}>{lead.assigned_to ? 'Reassign' : 'Assign'}</Button>
                  {!lead.assigned_to && <Button size="sm" variant="secondary" icon={Wand2} loading={busy}
                    onClick={() => run(() => api.post(`/leads/${id}/auto-assign`).then((r) => r.data), 'Lead auto-assigned by workload').then(refresh)}>Auto-assign</Button>}
                  {can('leads.delete') && <Button size="sm" variant="ghost" className="text-danger" icon={Trash2} onClick={() => setModal('delete')}>Delete</Button>}
                </div>
              )}
            </Card>
          )}
        </div>
        <Card className="lg:col-span-2" bodyClass="">
          <Tabs className="px-3 pt-1" value={tab} onChange={setTab}
            tabs={[{ value: 'activity', label: 'Activity history' }, { value: 'comms', label: 'Communication', count: related.data?.communications.length },
              { value: 'tasks', label: 'Follow-ups', count: related.data?.tasks.length }]} />
          {tab === 'activity' && <History data={hist.data} loading={hist.loading} />}
          {tab === 'comms' && <Timeline items={(related.data?.communications || []).map((c) => ({ id: c.id, type: c.channel, title: c.subject || labelize(c.channel), body: c.body, at: c.occurred_at, by: c.created_by?.full_name, internal: c.is_internal, status: c.delivery_status }))} loading={related.loading} />}
          {tab === 'tasks' && (related.data?.tasks.length ? (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {related.data.tasks.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div><p className="text-sm font-medium">{t.title}</p><p className="text-meta">{fmtDate(t.due_date)} · {t.assigned_to?.full_name}{t.outcome_notes ? ` · ${t.outcome_notes}` : ''}</p></div>
                  <StatusBadge status={t.status} />
                </li>
              ))}
            </ul>) : <EmptyState title="No follow-ups yet" />)}
        </Card>
      </div>

      <FormModal open={modal === 'edit'} onClose={() => setModal(null)} title="Edit lead" fields={leadFields(false)}
        defaultValues={{ ...lead, estimated_budget: lead.estimated_budget || '' }}
        onSubmit={async (v) => { const { data } = await api.patch(`/leads/${id}`, v); toast('Lead updated'); refresh(data); setModal(null) }} />
      <FormModal open={modal === 'assign'} onClose={() => setModal(null)} title={lead.assigned_to ? 'Reassign lead' : 'Assign lead'}
        fields={[{ name: 'user_id', label: 'Employee', type: 'user', roles: ['sales_executive', 'sales_manager'], required: true, full: true },
          { name: 'reason', label: 'Reason', type: 'textarea', required: !!lead.assigned_to }]}
        onSubmit={async (v) => { const { data } = await api.post(`/leads/${id}/assign`, v); toast('Lead assigned'); refresh(data); setModal(null) }} />
      <FormModal open={modal === 'convert'} onClose={() => setModal(null)} title="Convert to opportunity"
        description="Creates a client account (prospect), a primary contact and an opportunity. A lead can only be converted once."
        fields={[{ name: 'opportunity_name', label: 'Opportunity name', required: true, full: true },
          { name: 'value', label: 'Estimated deal value', type: 'money', required: true },
          { name: 'probability', label: 'Probability %', type: 'number', min: 0, max: 100, integer: true, omitEmpty: true },
          { name: 'expected_close_date', label: 'Expected closing date', type: 'date' },
          { name: 'account_name', label: 'Client account name' }]}
        defaultValues={{ opportunity_name: `${lead.company_name || lead.name} – ${lead.interested_service || 'Deal'}`, value: lead.estimated_budget || '', probability: 20, expected_close_date: addDaysISO(30), account_name: lead.company_name || lead.name }}
        submitLabel="Convert"
        onSubmit={async (v) => { const { data } = await api.post(`/leads/${id}/convert`, v); toast(`Opportunity ${data.code} created`); navigate(`/opportunities/${data.id}`) }} />
      <ConfirmDialog open={modal === 'disqualify'} onClose={() => setModal(null)} title="Disqualify lead" tone="danger" confirmLabel="Disqualify"
        reasonLabel="Reason for disqualification" reasonRequired busy={busy} onConfirm={(reason) => setStatus('disqualified', reason)} />
      <ConfirmDialog open={modal === 'delete'} onClose={() => setModal(null)} title="Delete lead?" tone="danger" confirmLabel="Delete" busy={busy}
        message="This permanently removes the lead and its follow-ups. Converted leads cannot be deleted."
        onConfirm={() => run(() => api.delete(`/leads/${id}`), 'Lead deleted').then(() => navigate('/leads'))} />
      <TaskModal open={modal === 'task'} onClose={() => setModal(null)} link={{ lead_id: lead.id }} onSaved={() => related.reload()} />
      <CommunicationModal open={modal === 'comm'} onClose={() => setModal(null)} link={{ lead_id: lead.id }} defaultRecipient={lead.email} onSaved={() => related.reload()} />
    </div>
  )
}
