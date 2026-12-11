import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Download, FileUp, Plus, UserPlus } from 'lucide-react'
import api, { download, errorMessage } from '../../services/api'
import { useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Badge, Button, Card, PageHeader, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { Modal } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { LEAD_SOURCES, LEAD_STATUSES, PRIORITIES } from '../../components/forms/shared'
import { fmtDate, labelize, money } from '../../utils/format'

export const leadFields = (canAssign) => [
  { name: 'name', label: 'Lead name', required: true },
  { name: 'company_name', label: 'Company name' },
  { name: 'email', label: 'Email', type: 'email', help: 'Email or phone is required' },
  { name: 'phone', label: 'Phone' },
  { name: 'customer_type', label: 'Customer type', type: 'select', required: true, options: ['business', 'individual'] },
  { name: 'source', label: 'Lead source', type: 'select', required: true, options: LEAD_SOURCES.filter((s) => s !== 'csv_import') },
  { name: 'interested_service', label: 'Interested service' },
  { name: 'estimated_budget', label: 'Estimated budget', type: 'money' },
  { name: 'priority', label: 'Priority', type: 'select', required: true, options: PRIORITIES },
  ...(canAssign ? [{ name: 'assigned_to_id', label: 'Assign to', type: 'user', roles: ['sales_executive', 'sales_manager'], placeholder: 'Auto-assign by workload', omitEmpty: true }] : []),
  { name: 'requirement', label: 'Requirement description', type: 'textarea' },
]

function ImportModal({ open, onClose, onDone }) {
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const ref = useRef(null)
  useEffect(() => { if (open) { setFile(null); setResult(null); setError(null) } }, [open])
  const submit = async () => {
    if (!file) return setError('Choose a CSV file first.')
    setBusy(true); setError(null)
    const fd = new FormData()
    fd.append('file', file)
    try {
      const { data } = await api.post('/leads/import', fd)
      setResult(data)
      onDone()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Import leads from CSV" description="Duplicates (same email or phone) are skipped automatically."
      footer={result ? <Button onClick={onClose}>Done</Button> : <>
        <Button variant="secondary" onClick={() => download('/leads/import/template')}>Download template</Button>
        <Button onClick={submit} loading={busy} icon={FileUp}>Import</Button>
      </>}>
      {error && <div className="mb-3"><Alert tone="red">{error}</Alert></div>}
      {!result ? (
        <button type="button" onClick={() => ref.current?.click()} className="flex w-full flex-col items-center rounded-xl border-2 border-dashed border-slate-300 px-4 py-8 text-center hover:border-primary-500 dark:border-slate-700">
          <FileUp className="mb-2 h-6 w-6 text-slate-400" />
          <span className="text-sm font-medium">{file ? file.name : 'Click to choose a .csv file'}</span>
          <span className="text-meta mt-1">Required column: name. Optional: company_name, email, phone, customer_type, interested_service, estimated_budget, requirement, priority. Max 2 MB.</span>
          <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        </button>
      ) : (
        <div className="space-y-3 text-sm">
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="card p-3"><p className="text-xl font-semibold text-success">{result.created}</p><p className="text-meta">Created</p></div>
            <div className="card p-3"><p className="text-xl font-semibold text-warning">{result.duplicates.length}</p><p className="text-meta">Duplicates skipped</p></div>
            <div className="card p-3"><p className="text-xl font-semibold text-danger">{result.errors.length}</p><p className="text-meta">Rows with errors</p></div>
          </div>
          {result.errors.length > 0 && (
            <div className="max-h-48 overflow-y-auto rounded-lg bg-red-50 p-3 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">
              {result.errors.map((e) => <p key={e.row}>Row {e.row}: {e.message}</p>)}
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

export default function LeadsList() {
  const { can } = useAuth()
  const { toast } = useUI()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [tab, setTab] = useState('all')
  const { state, update, params: q } = useListState({ status: params.get('status') || undefined })
  const query = { ...q, ...(tab === 'unassigned' ? { unassigned: true } : {}) }
  const { data, loading, error, reload } = useFetch('/leads', query)
  const [createOpen, setCreateOpen] = useState(params.get('new') === '1')
  const [importOpen, setImportOpen] = useState(false)

  useEffect(() => { if (params.get('new') === '1') { setCreateOpen(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])

  const columns = [
    { key: 'code', header: 'Lead ID', sortable: true, render: (r) => <span className="font-mono text-xs text-slate-500">{r.code}</span> },
    { key: 'name', header: 'Lead', sortable: true, render: (r) => (
      <div className="min-w-0"><p className="font-medium text-slate-900 dark:text-slate-100">{r.name}</p><p className="text-meta truncate">{r.company_name || r.email || r.phone}</p></div>) },
    { key: 'source', header: 'Source', render: (r) => <span className="text-slate-600 dark:text-slate-300">{labelize(r.source)}</span> },
    { key: 'estimated_budget', header: 'Budget', sortable: true, render: (r) => (r.estimated_budget ? money(r.estimated_budget, undefined) : '—') },
    { key: 'priority', header: 'Priority', sortable: true, render: (r) => <StatusBadge status={r.priority} /> },
    { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
    { key: 'assigned', header: 'Assigned to', render: (r) => r.assigned_to?.full_name || <Badge tone="amber">Unassigned</Badge> },
    { key: 'created_at', header: 'Created', sortable: true, render: (r) => fmtDate(r.created_at) },
  ]

  return (
    <div>
      <PageHeader title="Leads" description="Capture, qualify and route new business." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Leads' }]}
        actions={<>
          {can('leads.export') && <Button variant="secondary" icon={Download} onClick={() => download('/leads/export', null, { status: state.status, search: state.search || undefined }).catch(() => toast('Export failed', 'error'))}>Export</Button>}
          {can('leads.import') && <Button variant="secondary" icon={FileUp} onClick={() => setImportOpen(true)}>Import CSV</Button>}
          {can('leads.create') && <Button icon={Plus} onClick={() => setCreateOpen(true)}>New lead</Button>}
        </>} />
      {can('leads.assign') && (
        <Tabs className="mb-4" value={tab} onChange={(t) => { setTab(t); update({}) }}
          tabs={[{ value: 'all', label: 'All leads' }, { value: 'unassigned', label: <span className="flex items-center gap-1"><UserPlus className="h-3.5 w-3.5" />Unassigned queue</span> }]} />
      )}
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} placeholder="Search name, email, company…" />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={LEAD_STATUSES} placeholder="All statuses" />
          <FilterSelect value={state.source} onChange={(source) => update({ source })} options={LEAD_SOURCES} placeholder="All sources" />
          <FilterSelect value={state.priority} onChange={(priority) => update({ priority })} options={PRIORITIES} placeholder="All priorities" />
        </Toolbar>
        <DataTable columns={columns} data={data} loading={loading} error={error} onRetry={reload} sort={state.sort}
          onSort={(sort) => update({ sort })} onRowClick={(r) => navigate(`/leads/${r.id}`)} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={createOpen} onClose={() => setCreateOpen(false)} title="New lead" fields={leadFields(can('leads.assign'))}
        defaultValues={{ customer_type: 'business', source: 'manual', priority: 'medium' }}
        onSubmit={async (v) => {
          const { data: lead } = await api.post('/leads', v)
          toast(`Lead ${lead.code} created${lead.assigned_to ? ` and assigned to ${lead.assigned_to.full_name}` : ''}`)
          setCreateOpen(false)
          navigate(`/leads/${lead.id}`)
        }} />
      <ImportModal open={importOpen} onClose={() => setImportOpen(false)} onDone={reload} />
    </div>
  )
}
