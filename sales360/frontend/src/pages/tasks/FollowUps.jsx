import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, Clock, List, Plus, RotateCcw, UserCog, XCircle } from 'lucide-react'
import api from '../../services/api'
import { useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Badge, Button, Card, PageHeader, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { Modal } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { TaskModal } from '../../components/forms/shared'
import { History } from '../../components/common/Timeline'
import { fmtDate, labelize, todayISO } from '../../utils/format'

function TaskActions({ task, onChange, onClose }) {
  const { can } = useAuth()
  const { toast } = useUI()
  const [mode, setMode] = useState(null)
  const hist = useFetch(`/tasks/${task.id}/history`)
  const closed = ['completed', 'cancelled'].includes(task.status)
  const done = (d, msg) => { toast(msg); onChange(d); setMode(null); hist.reload() }
  return (
    <Modal open onClose={onClose} title={task.title} description={`${task.code} · due ${fmtDate(task.due_date)}${task.due_time ? ` ${task.due_time.slice(0, 5)}` : ''} · ${task.assigned_to?.full_name || ''}`} size="max-w-xl">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2"><StatusBadge status={task.status} /><StatusBadge status={task.priority} /><Badge>{labelize(task.task_type)}</Badge></div>
        {task.description && <p className="whitespace-pre-line text-sm">{task.description}</p>}
        {task.outcome_notes && <p className="rounded-lg bg-green-50 p-3 text-sm text-green-800 dark:bg-green-500/10 dark:text-green-200"><b>Outcome:</b> {task.outcome_notes}</p>}
        {task.status_reason && <p className="text-meta">Reason: {task.status_reason}</p>}
        {!closed && (
          <div className="flex flex-wrap gap-2">
            {task.status !== 'in_progress' && <Button size="sm" variant="secondary" icon={Clock} onClick={() => api.post(`/tasks/${task.id}/status`, { status: 'in_progress' }).then((r) => done(r.data, 'Marked in progress'))}>Start</Button>}
            <Button size="sm" variant="success" icon={CheckCircle2} onClick={() => setMode('complete')}>Complete</Button>
            <Button size="sm" variant="secondary" icon={RotateCcw} onClick={() => setMode('reschedule')}>Reschedule</Button>
            {can('tasks.assign') && <Button size="sm" variant="secondary" icon={UserCog} onClick={() => setMode('reassign')}>Reassign</Button>}
            <Button size="sm" variant="ghost" className="text-danger" icon={XCircle} onClick={() => setMode('cancel')}>Cancel</Button>
          </div>
        )}
        <div className="card"><p className="h-section px-5 pt-4">Follow-up history</p><History data={hist.data} loading={hist.loading} /></div>
      </div>
      <FormModal open={mode === 'complete'} onClose={() => setMode(null)} title="Complete follow-up" submitLabel="Complete"
        fields={[{ name: 'outcome_notes', label: 'Outcome notes', type: 'textarea', required: true, rules: { minLength: { value: 3, message: 'Describe the outcome' } } }]}
        onSubmit={async (v) => done((await api.post(`/tasks/${task.id}/status`, { status: 'completed', ...v })).data, 'Follow-up completed')} />
      <FormModal open={mode === 'cancel'} onClose={() => setMode(null)} title="Cancel follow-up" submitLabel="Cancel follow-up"
        fields={[{ name: 'reason', label: 'Reason', type: 'textarea', required: true }]}
        onSubmit={async (v) => done((await api.post(`/tasks/${task.id}/status`, { status: 'cancelled', ...v })).data, 'Follow-up cancelled')} />
      <FormModal open={mode === 'reschedule'} onClose={() => setMode(null)} title="Reschedule" submitLabel="Reschedule"
        fields={[{ name: 'due_date', label: 'New date', type: 'date', required: true, rules: { validate: (v) => v >= todayISO() || 'Date cannot be in the past' } }, { name: 'due_time', label: 'New time', type: 'time' },
          { name: 'reason', label: 'Reason', type: 'textarea', required: true }]}
        defaultValues={{ due_date: task.due_date < todayISO() ? todayISO() : task.due_date, due_time: task.due_time?.slice(0, 5) || '' }}
        onSubmit={async (v) => done((await api.post(`/tasks/${task.id}/reschedule`, v)).data, 'Follow-up rescheduled')} />
      <FormModal open={mode === 'reassign'} onClose={() => setMode(null)} title="Reassign follow-up" submitLabel="Reassign"
        fields={[{ name: 'user_id', label: 'Employee', type: 'user', required: true, full: true }, { name: 'reason', label: 'Reason', type: 'textarea' }]}
        onSubmit={async (v) => done((await api.post(`/tasks/${task.id}/reassign`, v)).data, 'Follow-up reassigned')} />
    </Modal>
  )
}

function Calendar({ onOpen, mine }) {
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1) })
  const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  const start = new Date(month); start.setDate(1 - ((month.getDay() + 6) % 7))
  const days = Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d })
  const { data } = useFetch('/tasks/calendar/range', { date_from: iso(days[0]), date_to: iso(days[41]), mine })
  const byDay = useMemo(() => (data || []).reduce((m, t) => ({ ...m, [t.due_date]: [...(m[t.due_date] || []), t] }), {}), [data])
  const today = todayISO()
  const dot = { overdue: 'bg-danger', completed: 'bg-success', cancelled: 'bg-slate-300', rescheduled: 'bg-warning' }
  return (
    <Card bodyClass="">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-slate-800">
        <h2 className="h-section">{month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</h2>
        <div className="flex gap-1">
          <button className="icon-btn h-8 w-8" aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft className="h-4 w-4" /></button>
          <Button size="sm" variant="secondary" onClick={() => { const d = new Date(); setMonth(new Date(d.getFullYear(), d.getMonth(), 1)) }}>Today</Button>
          <button className="icon-btn h-8 w-8" aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight className="h-4 w-4" /></button>
        </div>
      </div>
      <div className="grid grid-cols-7 border-b border-slate-100 text-center text-[11px] font-semibold uppercase text-slate-500 dark:border-slate-800">
        {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => <div key={d} className="py-2">{d}</div>)}
      </div>
      <div className="grid grid-cols-7">
        {days.map((d) => {
          const key = iso(d)
          const items = byDay[key] || []
          const out = d.getMonth() !== month.getMonth()
          return (
            <div key={key} className={`min-h-[92px] border-b border-r border-slate-100 p-1.5 dark:border-slate-800 ${out ? 'bg-slate-50/60 dark:bg-slate-900/40' : ''}`}>
              <p className={`mb-1 flex h-6 w-6 items-center justify-center rounded-full text-xs ${key === today ? 'bg-primary-600 font-semibold text-white' : out ? 'text-slate-400' : 'text-slate-600 dark:text-slate-300'}`}>{d.getDate()}</p>
              <div className="space-y-1">
                {items.slice(0, 3).map((t) => (
                  <button key={t.id} onClick={() => onOpen(t)} className="flex w-full items-center gap-1 truncate rounded bg-primary-50 px-1.5 py-0.5 text-left text-[11px] text-primary-800 hover:bg-primary-100 dark:bg-primary-500/10 dark:text-primary-100">
                    <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dot[t.status] || 'bg-primary-600'}`} />
                    <span className="truncate">{t.due_time ? `${t.due_time.slice(0, 5)} ` : ''}{t.title}</span>
                  </button>
                ))}
                {items.length > 3 && <p className="px-1 text-[10px] text-slate-500">+{items.length - 3} more</p>}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export default function FollowUps() {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const [view, setView] = useState(params.get('view') || 'upcoming')
  const [mode, setMode] = useState('list')
  const [mine, setMine] = useState(!can('tasks.view_all'))
  const { state, update, params: q } = useListState()
  const query = { ...q, ...(view !== 'all' && !['completed', 'cancelled'].includes(view) ? { view } : {}), ...(['completed', 'cancelled'].includes(view) ? { status: view } : {}), ...(mine ? { mine: true } : {}) }
  const { data, loading, error, reload } = useFetch('/tasks', query)
  const [open, setOpen] = useState(false)
  const [current, setCurrent] = useState(null)
  useEffect(() => { if (params.get('new') === '1') { setOpen(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])
  return (
    <div>
      <PageHeader title="Follow-ups" description="Every scheduled call, meeting and next step — with reminders and overdue tracking."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Follow-ups' }]}
        actions={<>
          <div className="flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
            <button className={`btn btn-sm ${mode === 'list' ? 'bg-slate-100 dark:bg-slate-800' : ''}`} onClick={() => setMode('list')}><List className="h-3.5 w-3.5" />List</button>
            <button className={`btn btn-sm ${mode === 'calendar' ? 'bg-slate-100 dark:bg-slate-800' : ''}`} onClick={() => setMode('calendar')}><CalendarDays className="h-3.5 w-3.5" />Calendar</button>
          </div>
          <Button icon={Plus} onClick={() => setOpen(true)}>New follow-up</Button>
        </>} />
      {can('tasks.view_all') && (
        <label className="mb-3 flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
          <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-primary-600" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only my follow-ups
        </label>
      )}
      {mode === 'calendar' ? <Calendar onOpen={setCurrent} mine={mine} /> : (
        <>
          <Tabs className="mb-4" value={view} onChange={(v) => { setView(v); update({}) }} tabs={[
            { value: 'upcoming', label: 'Upcoming' }, { value: 'today', label: 'Today' }, { value: 'overdue', label: 'Overdue' },
            { value: 'completed', label: 'Completed' }, { value: 'cancelled', label: 'Cancelled' }, { value: 'all', label: 'All' }]} />
          <Card bodyClass="">
            <Toolbar>
              <SearchInput value={state.search} onChange={(search) => update({ search })} />
              <FilterSelect value={state.task_type} onChange={(task_type) => update({ task_type })} options={['follow_up', 'call', 'meeting', 'email', 'general', 'renewal', 'onboarding']} placeholder="All types" />
            </Toolbar>
            <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={setCurrent} sort={state.sort} onSort={(sort) => update({ sort })}
              columns={[
                { key: 'title', header: 'Task', sortable: true, render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.title}</p><p className="text-meta">{r.code} · {labelize(r.task_type)}</p></div> },
                { key: 'due_date', header: 'Due', sortable: true, render: (r) => <span className={r.status === 'overdue' ? 'font-medium text-danger' : ''}>{fmtDate(r.due_date)}{r.due_time ? ` · ${r.due_time.slice(0, 5)}` : ''}</span> },
                { key: 'priority', header: 'Priority', sortable: true, render: (r) => <StatusBadge status={r.priority} /> },
                { key: 'assigned', header: 'Assigned to', render: (r) => r.assigned_to?.full_name || '—' },
                { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
              ]} />
            <Pagination data={data} onPage={(page) => update({ page })} />
          </Card>
        </>
      )}
      <TaskModal open={open} onClose={() => setOpen(false)} onSaved={reload} />
      {current && <TaskActions task={current} onClose={() => setCurrent(null)} onChange={(t) => { setCurrent(t); reload() }} />}
    </div>
  )
}
