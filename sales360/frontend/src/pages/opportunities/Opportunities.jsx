import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { FilePlus2, Pencil, Plus, ThumbsDown, Trophy } from 'lucide-react'
import api from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Button, Card, Detail, EmptyState, ErrorState, PageHeader, SkeletonRows, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { FormModal } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { CloseLostDialog, CloseWonDialog, ProposalCreateDialog, STAGES, STAGE_LABEL } from './dialogs'
import { addDaysISO, fmtDate, labelize, money } from '../../utils/format'

const oppFields = (canPickOwner) => [
  { name: 'name', label: 'Opportunity name', required: true, full: true },
  { name: 'account_id', label: 'Client account', type: 'account' },
  { name: 'value', label: 'Estimated deal value', type: 'money', required: true },
  { name: 'currency', label: 'Currency', placeholder: 'Org default' },
  { name: 'probability', label: 'Probability %', type: 'number', min: 0, max: 100, integer: true, omitEmpty: true },
  { name: 'expected_close_date', label: 'Expected closing date', type: 'date' },
  ...(canPickOwner ? [{ name: 'owner_id', label: 'Sales executive', type: 'user', roles: ['sales_executive', 'sales_manager', 'account_manager'], placeholder: 'Myself', omitEmpty: true }] : []),
  { name: 'notes', label: 'Notes', type: 'textarea' },
]

export function OpportunitiesList() {
  const navigate = useNavigate()
  const { can, user } = useAuth()
  const { toast } = useUI()
  const [params, setParams] = useSearchParams()
  const { state, update, params: q } = useListState({ status: 'open' })
  const { data, loading, error, reload } = useFetch('/opportunities', q)
  const [open, setOpen] = useState(false)
  useEffect(() => { if (params.get('new') === '1') { setOpen(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])
  const columns = [
    { key: 'name', header: 'Opportunity', sortable: true, render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.name}</p><p className="text-meta">{r.code}{r.account ? ` · ${r.account.name}` : ''}</p></div> },
    { key: 'stage', header: 'Stage', sortable: true, render: (r) => <StatusBadge status={r.stage} label={STAGE_LABEL[r.stage]} /> },
    { key: 'value', header: 'Value', sortable: true, render: (r) => money(r.final_value || r.value, r.currency) },
    { key: 'probability', header: 'Prob.', sortable: true, render: (r) => `${r.probability}%` },
    { key: 'expected_close_date', header: 'Expected close', sortable: true, render: (r) => fmtDate(r.expected_close_date) },
    { key: 'owner', header: 'Owner', render: (r) => r.owner?.full_name || '—' },
  ]
  return (
    <div>
      <PageHeader title="Opportunities" description="Track deals from requirement analysis to closure." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Opportunities' }]}
        actions={<>
          <Link to="/pipeline" className="btn-secondary">Pipeline board</Link>
          {can('opps.manage') && <Button icon={Plus} onClick={() => setOpen(true)}>New opportunity</Button>}
        </>} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={[{ value: 'open', label: 'Open' }, { value: 'closed', label: 'Closed' }]} placeholder="Open & closed" />
          <FilterSelect value={state.stage} onChange={(stage) => update({ stage })} options={STAGES.map((s) => ({ value: s, label: STAGE_LABEL[s] }))} placeholder="All stages" />
        </Toolbar>
        <DataTable columns={columns} data={data} loading={loading} error={error} onRetry={reload} sort={state.sort} onSort={(sort) => update({ sort })}
          onRowClick={(r) => navigate(`/opportunities/${r.id}`)} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New opportunity" fields={oppFields(['org_admin', 'sales_manager'].includes(user.role))}
        defaultValues={{ probability: 10, expected_close_date: addDaysISO(30) }}
        onSubmit={async (v) => { const { data: o } = await api.post('/opportunities', v); toast(`Opportunity ${o.code} created`); navigate(`/opportunities/${o.id}`) }} />
    </div>
  )
}

export function OpportunityDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can, user } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: opp, loading, error, reload, setData } = useFetch(`/opportunities/${id}`)
  const props = useFetch(`/opportunities/${id}/proposals`)
  const hist = useFetch(`/opportunities/${id}/history`)
  const [modal, setModal] = useState(null)
  const [tab, setTab] = useState('proposals')
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !opp) return <div className="card"><SkeletonRows rows={8} /></div>
  const closed = ['closed_won', 'closed_lost'].includes(opp.stage)
  const refresh = (d) => { if (d) setData(d); hist.reload(); props.reload() }
  const moveTo = (stage) => run(() => api.post(`/opportunities/${id}/stage`, { stage }).then((r) => r.data), `Moved to ${STAGE_LABEL[stage]}`).then(refresh).catch(() => {})

  return (
    <div className="space-y-4">
      <PageHeader title={opp.name} description={`${opp.code}${opp.account ? ` · ${opp.account.name}` : ''}${opp.is_renewal ? ' · Renewal' : ''}`}
        breadcrumbs={[{ label: 'Opportunities', to: '/opportunities' }, { label: opp.code }]}
        actions={!closed && <>
          {can('opps.manage') && <Button variant="secondary" icon={Pencil} onClick={() => setModal('edit')}>Edit</Button>}
          {can('proposals.manage') && <Button variant="secondary" icon={FilePlus2} onClick={() => setModal('proposal')}>New proposal</Button>}
          {can('opps.close') && <Button variant="secondary" icon={ThumbsDown} className="text-danger" onClick={() => setModal('lost')}>Close lost</Button>}
          {can('opps.close') && <Button variant="success" icon={Trophy} onClick={() => setModal('won')}>Close won</Button>}
        </>} />

      {/* Stage stepper */}
      <div className="card overflow-x-auto p-2">
        <ol className="flex min-w-max gap-1">
          {STAGES.slice(0, 5).map((s, i) => {
            const idx = STAGES.indexOf(opp.stage)
            const done = opp.stage === 'closed_won' || i < idx
            const current = s === opp.stage
            return (
              <li key={s} className="flex-1">
                <button disabled={closed || busy || !can('opps.manage')} onClick={() => moveTo(s)}
                  className={`w-full rounded-lg px-3 py-2 text-left text-xs font-medium transition ${current ? 'bg-primary-600 text-white' : done ? 'bg-primary-50 text-primary-700 dark:bg-primary-500/10 dark:text-primary-200' : 'bg-slate-50 text-slate-500 hover:bg-slate-100 dark:bg-slate-800/60'}`}>
                  <span className="block text-[10px] opacity-70">Step {i + 1}</span>{STAGE_LABEL[s]}
                </button>
              </li>
            )
          })}
          <li className="flex-1"><div className={`rounded-lg px-3 py-2 text-xs font-medium ${opp.stage === 'closed_won' ? 'bg-success text-white' : opp.stage === 'closed_lost' ? 'bg-danger text-white' : 'bg-slate-50 text-slate-500 dark:bg-slate-800/60'}`}><span className="block text-[10px] opacity-70">Outcome</span>{closed ? STAGE_LABEL[opp.stage] : 'Open'}</div></li>
        </ol>
      </div>
      {opp.stage === 'closed_lost' && <Alert tone="red">Lost — {labelize(opp.loss_reason)}: {opp.loss_comments}</Alert>}
      {opp.stage === 'closed_won' && <Alert tone="green">Won on {fmtDate(opp.closed_at)} for {money(opp.final_value, opp.currency)}.{opp.account && <> <Link to={`/companies/${opp.account.id}`} className="font-medium underline">Open client</Link></>}</Alert>}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Details">
          <dl className="grid grid-cols-2 gap-4">
            <Detail label="Estimated value">{money(opp.value, opp.currency)}</Detail>
            <Detail label="Probability">{opp.probability}%</Detail>
            <Detail label="Weighted value">{money((Number(opp.value) * opp.probability) / 100, opp.currency)}</Detail>
            <Detail label="Expected close">{fmtDate(opp.expected_close_date)}</Detail>
            <Detail label="Owner">{opp.owner?.full_name}</Detail>
            <Detail label="Client">{opp.account ? <Link className="text-primary-600 hover:underline" to={`/companies/${opp.account.id}`}>{opp.account.name}</Link> : '—'}</Detail>
            <Detail label="Lead">{opp.lead_id ? <Link className="text-primary-600 hover:underline" to={`/leads/${opp.lead_id}`}>View lead</Link> : '—'}</Detail>
            <Detail label="Created">{fmtDate(opp.created_at)}</Detail>
          </dl>
          {opp.notes && <p className="mt-4 whitespace-pre-line border-t border-slate-100 pt-4 text-sm dark:border-slate-800">{opp.notes}</p>}
        </Card>
        <Card className="lg:col-span-2" bodyClass="">
          <Tabs className="px-3 pt-1" value={tab} onChange={setTab} tabs={[{ value: 'proposals', label: 'Proposals', count: props.data?.length }, { value: 'history', label: 'History' }]} />
          {tab === 'history' ? <History data={hist.data} loading={hist.loading} /> : props.data?.length ? (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {props.data.map((p) => (
                <li key={p.id}><Link to={`/proposals/${p.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <div><p className="text-sm font-medium">{p.title}</p><p className="text-meta">{p.code} · v{p.current_version} · valid until {fmtDate(p.current.valid_until)}</p></div>
                  <div className="flex items-center gap-3"><span className="text-sm font-semibold">{money(p.current.total_amount, p.current.currency)}</span><StatusBadge status={p.status} /></div>
                </Link></li>
              ))}
            </ul>
          ) : <EmptyState title="No proposals yet" description="Create a proposal, get it approved and send it to the client." />}
        </Card>
      </div>

      <FormModal open={modal === 'edit'} onClose={() => setModal(null)} title="Edit opportunity"
        fields={oppFields(['org_admin', 'sales_manager'].includes(user.role)).map((f) => (f.name === 'owner_id' ? { ...f, omitEmpty: true } : f))}
        defaultValues={{ ...opp, account_id: opp.account?.id ?? '', owner_id: opp.owner?.id ?? '' }}
        onSubmit={async (v) => { const { data } = await api.patch(`/opportunities/${id}`, v); toast('Opportunity updated'); refresh(data); setModal(null) }} />
      <ProposalCreateDialog opp={opp} open={modal === 'proposal'} onClose={() => setModal(null)} onDone={(p) => navigate(`/proposals/${p.id}`)} />
      <CloseWonDialog opp={opp} open={modal === 'won'} onClose={() => setModal(null)} onDone={refresh} />
      <CloseLostDialog opp={opp} open={modal === 'lost'} onClose={() => setModal(null)} onDone={refresh} />
    </div>
  )
}
