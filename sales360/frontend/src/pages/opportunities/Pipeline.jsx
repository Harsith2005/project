import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CalendarDays, GripVertical } from 'lucide-react'
import api, { errorMessage } from '../../services/api'
import { useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Avatar, Card, ErrorState, PageHeader, Skeleton, StatCard, Tabs } from '../../components/common/ui'
import { DataTable } from '../../components/common/DataTable'
import { BarsChart, DonutChart } from '../../components/charts/Charts'
import { CloseLostDialog, CloseWonDialog } from './dialogs'
import { fmtDate, labelize, money } from '../../utils/format'

const COLORS = {
  requirement_analysis: 'bg-slate-400', proposal_preparation: 'bg-sky-500', proposal_sent: 'bg-primary-600',
  negotiation: 'bg-amber-500', awaiting_acceptance: 'bg-secondary-600', closed_won: 'bg-success', closed_lost: 'bg-danger',
}

function Board() {
  const { can } = useAuth()
  const { toast } = useUI()
  const navigate = useNavigate()
  const [owner, setOwner] = useState('')
  const { data, loading, error, reload, setData } = useFetch('/opportunities/pipeline', owner ? { owner_id: owner } : {})
  const [drag, setDrag] = useState(null)
  const [over, setOver] = useState(null)
  const [closing, setClosing] = useState(null)
  const team = useFetch('/users', { employees_only: true }, { enabled: can('leads.view_all') })
  const editable = can('opps.manage')
  const cur = undefined // organization default currency

  const moveLocal = (opp, to) => setData((cols) => cols.map((c) => ({
    ...c,
    items: c.stage === to ? [{ ...opp, stage: to }, ...c.items.filter((i) => i.id !== opp.id)] : c.items.filter((i) => i.id !== opp.id),
  })))

  const onDrop = async (stage) => {
    setOver(null)
    const opp = drag
    setDrag(null)
    if (!opp || opp.stage === stage) return
    if (['closed_won', 'closed_lost'].includes(opp.stage)) return toast('Closed opportunities cannot be moved.', 'warning')
    if (stage === 'closed_won' || stage === 'closed_lost') return setClosing({ opp, stage })
    const snapshot = data
    moveLocal(opp, stage)
    try {
      await api.post(`/opportunities/${opp.id}/stage`, { stage })
      toast(`${opp.code} moved to ${labelize(stage)}`)
      reload()
    } catch (e) {
      setData(snapshot) // roll back the optimistic move
      toast(errorMessage(e), 'error', 7000)
    }
  }

  if (error) return <ErrorState message={error} onRetry={reload} />
  return (
    <>
      {can('leads.view_all') && (
        <div className="mb-3 flex items-center gap-2">
          <select className="input w-56" value={owner} onChange={(e) => setOwner(e.target.value)} aria-label="Filter by owner">
            <option value="">All owners</option>
            {(team.data || []).map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}
          </select>
          <span className="text-meta">Drag cards between columns. Dropping on Closed Won/Lost asks for the required details.</span>
        </div>
      )}
      <div className="-mx-3 flex gap-3 overflow-x-auto px-3 pb-4 sm:-mx-6 sm:px-6">
        {(loading && !data ? Array.from({ length: 7 }).map((_, i) => ({ stage: i })) : data).map((col) => (
          <section key={col.stage} aria-label={col.label}
            onDragOver={(e) => { if (editable && drag) { e.preventDefault(); setOver(col.stage) } }}
            onDragLeave={() => setOver(null)} onDrop={() => onDrop(col.stage)}
            className={`flex w-72 shrink-0 flex-col rounded-xl border bg-slate-100/60 transition-colors dark:bg-slate-900/50 ${over === col.stage ? 'border-primary-500 bg-primary-50/60 dark:bg-primary-500/10' : 'border-transparent'}`}>
            {col.label ? (
              <header className="px-3 pb-2 pt-3">
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${COLORS[col.stage]}`} />
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{col.label}</h3>
                  <span className="chip ml-auto">{col.count}</span>
                </div>
                <p className="mt-1 text-xs text-slate-500">{money(col.total, cur, { compact: true })} · weighted {money(col.weighted, cur, { compact: true })}</p>
              </header>
            ) : <div className="p-3"><Skeleton className="h-8" /></div>}
            <div className="flex min-h-[120px] flex-1 flex-col gap-2 px-2 pb-2">
              {(col.items || []).map((o) => (
                <article key={o.id} draggable={editable && !['closed_won', 'closed_lost'].includes(o.stage)}
                  onDragStart={() => setDrag(o)} onDragEnd={() => { setDrag(null); setOver(null) }}
                  onClick={() => navigate(`/opportunities/${o.id}`)} tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && navigate(`/opportunities/${o.id}`)}
                  className={`card group cursor-pointer p-3 transition hover:border-primary-300 hover:shadow-pop ${drag?.id === o.id ? 'opacity-50' : ''}`}>
                  <div className="flex items-start gap-1.5">
                    {editable && <GripVertical className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-300 group-hover:text-slate-400" />}
                    <div className="min-w-0 flex-1">
                      <p className="line-clamp-2 text-sm font-medium text-slate-800 dark:text-slate-100">{o.name}</p>
                      <p className="text-meta truncate">{o.account?.name || o.code}</p>
                    </div>
                  </div>
                  <div className="mt-3 flex items-center justify-between">
                    <span className="text-sm font-semibold">{money(o.final_value || o.value, o.currency, { compact: true })}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-[11px] text-slate-500">{o.probability}%</span>
                      {o.owner && <Avatar name={o.owner.full_name} size="h-6 w-6 text-[9px]" />}
                    </span>
                  </div>
                  {o.expected_close_date && !['closed_won', 'closed_lost'].includes(o.stage) && (
                    <p className="mt-2 flex items-center gap-1 text-[11px] text-slate-500"><CalendarDays className="h-3 w-3" />{fmtDate(o.expected_close_date)}</p>
                  )}
                </article>
              ))}
              {col.items && !col.items.length && <p className="py-6 text-center text-xs text-slate-400">Drop here</p>}
            </div>
          </section>
        ))}
      </div>
      <CloseWonDialog opp={closing?.stage === 'closed_won' ? closing.opp : null} open={closing?.stage === 'closed_won'} onClose={() => setClosing(null)} onDone={reload} />
      <CloseLostDialog opp={closing?.stage === 'closed_lost' ? closing.opp : null} open={closing?.stage === 'closed_lost'} onClose={() => setClosing(null)} onDone={reload} />
    </>
  )
}

function Forecast() {
  const { data, loading, error, reload } = useFetch('/opportunities/forecast')
  if (error) return <ErrorState message={error} onRetry={reload} />
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Sales forecast" description="Open pipeline vs probability-weighted value by expected close month" className="lg:col-span-2">
        {loading ? <Skeleton className="h-64" /> : <BarsChart data={data} x="month" money series={[{ key: 'pipeline', label: 'Pipeline' }, { key: 'weighted', label: 'Weighted forecast' }]} height={280} />}
      </Card>
      <Card title="By month" bodyClass="">
        <DataTable loading={loading} data={data} rowKey="month" columns={[
          { key: 'month', header: 'Month' }, { key: 'count', header: 'Deals' },
          { key: 'weighted', header: 'Weighted', render: (r) => money(r.weighted, undefined, { compact: true }) }]} />
      </Card>
    </div>
  )
}

function WinLoss() {
  const { data, loading, error, reload } = useFetch('/opportunities/win-loss')
  if (error) return <ErrorState message={error} onRetry={reload} />
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Deals won" value={data?.won ?? '—'} loading={loading} tone="green" />
        <StatCard label="Deals lost" value={data?.lost ?? '—'} loading={loading} tone="red" />
        <StatCard label="Win rate" value={`${data?.win_rate ?? 0}%`} loading={loading} />
        <StatCard label="Won value" value={money(data?.won_value, undefined, { compact: true })} loading={loading} tone="green" />
      </div>
      <Card title="Loss reasons" description="Why we lose deals">
        {loading ? <Skeleton className="h-60" /> : data.loss_reasons.length
          ? <DonutChart data={data.loss_reasons.map((r) => ({ name: labelize(r.reason), value: r.count }))} />
          : <p className="text-meta py-10 text-center">No lost deals recorded.</p>}
      </Card>
    </div>
  )
}

export default function Pipeline() {
  const [tab, setTab] = useState('board')
  return (
    <div>
      <PageHeader title="Sales pipeline" description="Visual Kanban of every open deal, with forecasting and win/loss analysis."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Pipeline' }]} />
      <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[{ value: 'board', label: 'Board' }, { value: 'forecast', label: 'Forecast' }, { value: 'winloss', label: 'Won / lost analysis' }]} />
      {tab === 'board' && <Board />}
      {tab === 'forecast' && <Forecast />}
      {tab === 'winloss' && <WinLoss />}
    </div>
  )
}
