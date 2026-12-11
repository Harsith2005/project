import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { CheckCircle2, FileDown, Pencil, Send, Undo2, UserCheck } from 'lucide-react'
import api, { openPdf } from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Button, Card, ErrorState, PageHeader, SkeletonRows, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { ConfirmDialog } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { fmtDate, fmtDateTime, money } from '../../utils/format'

const STATUSES = ['draft', 'pending_approval', 'approved', 'sent', 'accepted', 'rejected', 'revision_requested', 'expired', 'withdrawn']

export function ProposalsList() {
  const navigate = useNavigate()
  const { state, update, params } = useListState()
  const { data, loading, error, reload } = useFetch('/proposals', params)
  return (
    <div>
      <PageHeader title="Proposals" description="Create, approve and send proposals. Create new ones from an opportunity."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Proposals' }]} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={STATUSES} placeholder="All statuses" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => navigate(`/proposals/${r.id}`)} columns={[
          { key: 'title', header: 'Proposal', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.title}</p><p className="text-meta">{r.code} · v{r.current_version}</p></div> },
          { key: 'client', header: 'Client', render: (r) => r.client_name },
          { key: 'total', header: 'Total', render: (r) => money(r.current.total_amount, r.current.currency) },
          { key: 'valid', header: 'Valid until', render: (r) => <span className={r.is_expired ? 'text-danger' : ''}>{fmtDate(r.current.valid_until)}</span> },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
    </div>
  )
}

function Preview({ p, v }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 text-slate-800 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200 sm:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row">
        <div><p className="text-xs font-semibold uppercase tracking-wider text-primary-600">Proposal</p><h2 className="mt-1 text-xl font-semibold">{p.title}</h2><p className="text-meta">{p.code} · Version {v.version_number}</p></div>
        <div className="text-sm sm:text-right"><p className="text-meta">Prepared for</p><p className="font-medium">{p.client_name}</p><p className="text-meta whitespace-pre-line">{p.client_address}</p><p className="text-meta">{p.client_email}</p></div>
      </div>
      <div className="mt-6 overflow-x-auto">
        <table className="tbl">
          <thead><tr><th>Service</th><th className="text-right">Qty</th><th className="text-right">Unit price</th><th className="text-right">Discount</th><th className="text-right">Tax</th></tr></thead>
          <tbody><tr>
            <td className="whitespace-pre-line">{v.service_description}</td><td className="text-right">{Number(v.quantity)}</td>
            <td className="text-right">{money(v.unit_price, v.currency)}</td><td className="text-right">{money(v.discount, v.currency)}</td><td className="text-right">{Number(v.tax_rate)}%</td>
          </tr></tbody>
        </table>
      </div>
      <dl className="ml-auto mt-4 w-full max-w-xs space-y-1.5 text-sm">
        <div className="flex justify-between"><dt className="text-meta">Gross</dt><dd>{money(v.gross_amount, v.currency)}</dd></div>
        <div className="flex justify-between"><dt className="text-meta">Discount</dt><dd>− {money(v.discount, v.currency)}</dd></div>
        <div className="flex justify-between"><dt className="text-meta">Tax</dt><dd>{money(v.tax_amount, v.currency)}</dd></div>
        <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold dark:border-slate-700"><dt>Total</dt><dd>{money(v.total_amount, v.currency)}</dd></div>
      </dl>
      <div className="mt-6 grid gap-4 text-sm sm:grid-cols-3">
        <div><p className="text-meta">Payment terms</p><p className="whitespace-pre-line">{v.payment_terms || '—'}</p></div>
        <div><p className="text-meta">Delivery timeline</p><p>{v.delivery_timeline || '—'}</p></div>
        <div><p className="text-meta">Valid until</p><p>{fmtDate(v.valid_until)}</p></div>
      </div>
      {v.change_note && <p className="text-meta mt-4">Change note: {v.change_note}</p>}
    </div>
  )
}

export function ProposalDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: p, loading, error, reload, setData } = useFetch(`/proposals/${id}`)
  const hist = useFetch(`/proposals/${id}/history`)
  const [modal, setModal] = useState(null)
  const [version, setVersion] = useState(null)
  const [tab, setTab] = useState('preview')
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !p) return <div className="card"><SkeletonRows rows={8} /></div>
  const update = (d) => { setData(d); hist.reload(); setVersion(null) }
  const act = (path, body, msg) => run(() => api.post(`/proposals/${id}/${path}`, body).then((r) => r.data), msg).then(update).catch(() => {})
  const v = p.versions.find((x) => x.version_number === version) || p.current
  const editable = !['accepted', 'withdrawn', 'pending_approval'].includes(p.status) && can('proposals.manage')
  const willVersion = p.status !== 'draft' || p.approved_at || p.sent_at

  return (
    <div className="space-y-4">
      <PageHeader title={p.title} description={`${p.code} · ${p.client_name} · ${p.opportunity.name}`}
        breadcrumbs={[{ label: 'Proposals', to: '/proposals' }, { label: p.code }]}
        actions={<>
          <Button variant="secondary" icon={FileDown} onClick={() => openPdf(`/proposals/${id}/pdf?version=${v.version_number}`)}>PDF</Button>
          {editable && <Button variant="secondary" icon={Pencil} onClick={() => setModal('revise')}>{willVersion ? 'Revise (new version)' : 'Edit draft'}</Button>}
          {p.status === 'draft' && can('proposals.manage') && <Button loading={busy} onClick={() => act('submit', {}, 'Submitted for approval')}>Submit for approval</Button>}
          {p.status === 'pending_approval' && can('proposals.approve') && <>
            <Button variant="secondary" icon={Undo2} onClick={() => setModal('return')}>Return</Button>
            <Button variant="success" icon={CheckCircle2} loading={busy} onClick={() => act('decision', { approve: true }, 'Proposal approved')}>Approve</Button>
          </>}
          {p.status === 'approved' && can('proposals.manage') && <Button icon={Send} onClick={() => setModal('send')}>Send to client</Button>}
          {p.status === 'sent' && can('proposals.manage') && <Button icon={UserCheck} onClick={() => setModal('response')}>Record client response</Button>}
        </>} />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={p.status} />
        {p.is_expired && !['accepted', 'withdrawn'].includes(p.status) && <Alert tone="red">The validity date has passed — this proposal can no longer be accepted. Revise it to issue a new version.</Alert>}
      </div>
      {p.status === 'pending_approval' && !can('proposals.approve') && <Alert tone="amber">Waiting for a Sales Manager to approve. Approved proposals can be sent externally.</Alert>}
      {p.status === 'accepted' && <Alert tone="green" icon={CheckCircle2}>Accepted (v{p.accepted_version}) on {fmtDateTime(p.responded_at)}. {p.client_response_note} <Link to={`/opportunities/${p.opportunity_id}`} className="font-medium underline">Close the deal</Link></Alert>}
      {p.status === 'revision_requested' && <Alert tone="amber">Client requested a revision: {p.client_response_note}</Alert>}
      {p.status === 'rejected' && <Alert tone="red">Client rejected: {p.client_response_note}</Alert>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Tabs className="mb-3" value={tab} onChange={setTab} tabs={[{ value: 'preview', label: 'Preview' }, { value: 'history', label: 'Activity' }]} />
          {tab === 'preview' ? <Preview p={p} v={v} /> : <Card bodyClass=""><History data={hist.data} loading={hist.loading} /></Card>}
        </div>
        <Card title="Version history" bodyClass="">
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {p.versions.map((x) => (
              <li key={x.id}>
                <button onClick={() => { setVersion(x.version_number); setTab('preview') }} className={`flex w-full items-center justify-between px-4 py-3 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 ${x.version_number === v.version_number ? 'bg-primary-50/60 dark:bg-primary-500/10' : ''}`}>
                  <div><p className="text-sm font-medium">Version {x.version_number}{x.version_number === p.current_version && ' (current)'}{x.version_number === p.accepted_version && ' · accepted'}</p><p className="text-meta">{fmtDateTime(x.created_at)}{x.change_note ? ` · ${x.change_note}` : ''}</p></div>
                  <span className="text-sm font-semibold">{money(x.total_amount, x.currency)}</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <FormModal open={modal === 'revise'} onClose={() => setModal(null)} title={willVersion ? 'Create new version' : 'Edit draft'}
        description={willVersion ? 'The current version is preserved. The new version returns to draft and needs approval again.' : undefined}
        fields={[
          { name: 'service_description', label: 'Service description', type: 'textarea', required: true, rows: 4 },
          { name: 'quantity', label: 'Quantity', type: 'number', required: true, step: '0.01' },
          { name: 'unit_price', label: 'Unit price', type: 'money', required: true },
          { name: 'discount', label: 'Discount', type: 'money' },
          { name: 'tax_rate', label: 'Tax %', type: 'number', min: 0, max: 100, step: '0.01' },
          { name: 'payment_terms', label: 'Payment terms', type: 'textarea', rows: 2 },
          { name: 'delivery_timeline', label: 'Delivery timeline' },
          { name: 'valid_until', label: 'Valid until', type: 'date' },
          ...(willVersion ? [{ name: 'change_note', label: 'What changed?', full: true }] : []),
        ]}
        defaultValues={{ ...p.current, quantity: Number(p.current.quantity), tax_rate: Number(p.current.tax_rate), change_note: '' }}
        onSubmit={async (vals) => { const { data } = await api.put(`/proposals/${id}/content`, { ...vals, discount: vals.discount ?? 0, tax_rate: vals.tax_rate ?? 0 }); toast(willVersion ? `Version ${data.current_version} created` : 'Draft saved'); update(data); setModal(null) }} />
      <FormModal open={modal === 'send'} onClose={() => setModal(null)} title="Send proposal to client" submitLabel="Send"
        description="Releases the approved proposal to the client portal and, optionally, emails it through the configured provider."
        fields={[{ name: 'email_client', label: `Email ${p.client_email || 'the client'} now`, type: 'checkbox' }, { name: 'message', label: 'Message (optional)', type: 'textarea' }]}
        defaultValues={{ email_client: !!p.client_email }}
        onSubmit={async (vals) => {
          const { data } = await api.post(`/proposals/${id}/send`, vals)
          const d = data.delivery
          toast(d ? (d.status === 'sent' ? 'Proposal sent and emailed.' : `Proposal released. Email not sent: ${d.detail}`) : 'Proposal released to client portal.', d && d.status !== 'sent' ? 'warning' : 'success', 8000)
          update(data); setModal(null)
        }} />
      <FormModal open={modal === 'response'} onClose={() => setModal(null)} title="Record client response"
        description="Use this when the client responded outside the portal. Add evidence (signed copy, email reference)."
        fields={[{ name: 'response', label: 'Response', type: 'select', required: true, full: true, options: [{ value: 'accept', label: 'Accepted' }, { value: 'reject', label: 'Rejected' }, { value: 'request_revision', label: 'Revision requested' }] },
          { name: 'note', label: 'Evidence / note', type: 'textarea', required: true }]}
        defaultValues={{ response: 'accept' }}
        onSubmit={async (vals) => { const { data } = await api.post(`/proposals/${id}/client-response`, vals); toast('Client response recorded'); update(data); setModal(null) }} />
      <ConfirmDialog open={modal === 'return'} onClose={() => setModal(null)} title="Return proposal for changes" reasonLabel="What needs to change?" reasonRequired busy={busy}
        onConfirm={(note) => act('decision', { approve: false, note }, 'Proposal returned to draft').then(() => setModal(null))} />
    </div>
  )
}
