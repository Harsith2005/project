import { useRef, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams } from 'react-router-dom'
import { FileDown, FileSignature, Headphones, Home, LogOut, Moon, Paperclip, Plus, Receipt, Send, Sun } from 'lucide-react'
import api, { download, errorMessage, openPdf } from '../../services/api'
import { useAction, useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Avatar, Button, Card, EmptyState, ErrorState, PageHeader, SkeletonRows, StatCard, StatusBadge } from '../../components/common/ui'
import { DataTable } from '../../components/common/DataTable'
import { FormModal } from '../../components/forms/FormModal'
import { Logo } from '../../components/layout/Sidebar'
import { fmtDate, money, timeAgo } from '../../utils/format'

export function PortalLayout() {
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useUI()
  const navigate = useNavigate()
  const links = [['/portal', 'Overview', Home], ['/portal/tickets', 'Support', Headphones], ['/portal/proposals', 'Proposals', FileSignature], ['/portal/invoices', 'Invoices', Receipt]]
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-slate-200/70 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Logo /><span className="chip">Client portal</span>
          <nav className="ml-4 hidden gap-1 md:flex">
            {links.map(([to, label, I]) => <NavLink key={to} to={to} end={to === '/portal'} className={({ isActive }) => `flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm ${isActive ? 'bg-primary-50 font-medium text-primary-700 dark:bg-primary-500/10 dark:text-primary-200' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}><I className="h-4 w-4" />{label}</NavLink>)}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button className="icon-btn" onClick={toggleTheme} aria-label="Toggle theme">{theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}</button>
            <Avatar name={user?.full_name} />
            <button className="icon-btn" aria-label="Sign out" onClick={async () => { await logout(); navigate('/login') }}><LogOut className="h-4 w-4" /></button>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 md:hidden">
          {links.map(([to, label]) => <NavLink key={to} to={to} end={to === '/portal'} className={({ isActive }) => `rounded-lg px-3 py-1.5 text-sm ${isActive ? 'bg-primary-50 text-primary-700' : 'text-slate-600'}`}>{label}</NavLink>)}
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6"><Outlet /></main>
    </div>
  )
}

export function PortalHome() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useFetch('/portal/overview')
  if (error) return <ErrorState message={error} onRetry={reload} />
  return (
    <div className="space-y-5">
      <PageHeader title={`Welcome, ${user.full_name.split(' ')[0]}`} description={data ? `${data.account.name} · Account manager: ${data.account.account_manager || '—'}` : ''} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Open support tickets" value={data?.open_tickets} loading={loading} icon={Headphones} to="/portal/tickets" />
        <StatCard label="Proposals awaiting you" value={data?.proposals_awaiting} loading={loading} icon={FileSignature} tone="violet" to="/portal/proposals" />
        <StatCard label="Unpaid invoices" value={data?.unpaid_invoices} loading={loading} icon={Receipt} tone="amber" to="/portal/invoices" />
        <StatCard label="Outstanding balance" value={money(data?.outstanding_balance)} loading={loading} tone="amber" />
      </div>
      {data?.account.account_manager_email && <Alert tone="indigo">Questions? Contact your account manager at <a className="font-medium underline" href={`mailto:${data.account.account_manager_email}`}>{data.account.account_manager_email}</a> or raise a support ticket.</Alert>}
    </div>
  )
}

export function PortalTickets() {
  const navigate = useNavigate()
  const { toast } = useUI()
  const { data, loading, error, reload } = useFetch('/portal/tickets')
  const [open, setOpen] = useState(false)
  return (
    <div>
      <PageHeader title="Support" actions={<Button icon={Plus} onClick={() => setOpen(true)}>New request</Button>} />
      <Card bodyClass="">
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => navigate(`/portal/tickets/${r.id}`)} empty={<EmptyState title="No support requests" />} columns={[
          { key: 'subject', header: 'Request', render: (r) => <div><p className="font-medium">{r.subject}</p><p className="text-meta">{r.code}</p></div> },
          { key: 'priority', header: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
          { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'created_at', header: 'Opened', render: (r) => fmtDate(r.created_at) }]} />
      </Card>
      <FormModal open={open} onClose={() => setOpen(false)} title="New support request" fields={[
        { name: 'subject', label: 'Subject', required: true, full: true }, { name: 'priority', label: 'Priority', type: 'select', required: true, options: ['low', 'medium', 'high', 'critical'] },
        { name: 'description', label: 'Describe the issue', type: 'textarea', required: true, rows: 5 }]} defaultValues={{ priority: 'medium' }}
        onSubmit={async (v) => { const { data: t } = await api.post('/portal/tickets', v); toast(`Request ${t.code} submitted`); navigate(`/portal/tickets/${t.id}`) }} />
    </div>
  )
}

export function PortalTicket() {
  const { id } = useParams()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: t, loading, error, reload, setData } = useFetch(`/portal/tickets/${id}`)
  const [reply, setReply] = useState('')
  const ref = useRef(null)
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !t) return <SkeletonRows />
  const upload = async (file) => {
    if (!file) return
    const fd = new FormData(); fd.append('file', file)
    try { await api.post(`/portal/tickets/${id}/attachments`, fd); toast('File uploaded'); reload() } catch (e) { toast(errorMessage(e), 'error') } finally { ref.current.value = '' }
  }
  return (
    <div className="space-y-4">
      <PageHeader title={t.subject} description={`${t.code} · opened ${fmtDate(t.created_at)}`} breadcrumbs={[{ label: 'Support', to: '/portal/tickets' }, { label: t.code }]} />
      <div className="flex gap-2"><StatusBadge status={t.status} /><StatusBadge status={t.priority} /></div>
      {t.resolution_notes && <Alert tone="green">Resolution: {t.resolution_notes}</Alert>}
      <Card bodyClass="p-5 space-y-4">
        <div className="rounded-xl bg-slate-50 p-4 text-sm dark:bg-slate-800/50">{t.description}</div>
        {t.messages.map((m) => (
          <div key={m.id} className={`flex gap-3 ${m.from_client ? 'flex-row-reverse' : ''}`}>
            <Avatar name={m.author} size="h-8 w-8 text-[10px]" />
            <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${m.from_client ? 'bg-primary-600 text-white' : 'bg-slate-100 dark:bg-slate-800'}`}>
              <p className="whitespace-pre-line">{m.body}</p><p className="mt-1 text-[11px] opacity-70">{m.author} · {timeAgo(m.created_at)}</p>
            </div>
          </div>
        ))}
        {t.attachments.length > 0 && <div className="flex flex-wrap gap-2">{t.attachments.map((a) => <button key={a.id} className="chip" onClick={() => download(`/portal/attachments/${a.id}`, a.filename)}><Paperclip className="mr-1 h-3 w-3" />{a.filename}</button>)}</div>}
        {t.status !== 'closed' && (
          <form className="rounded-xl border border-slate-200 p-2 dark:border-slate-700" onSubmit={async (e) => {
            e.preventDefault(); if (!reply.trim()) return
            const d = await run(() => api.post(`/portal/tickets/${id}/messages`, { body: reply }).then((r) => r.data), 'Message sent').catch(() => null)
            if (d) { setData(d); setReply('') }
          }}>
            <textarea className="w-full resize-none border-0 bg-transparent p-2 text-sm focus:outline-none" rows={3} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write a message…" aria-label="Message" />
            <div className="flex justify-between">
              <button type="button" className="flex items-center gap-1 text-xs text-slate-500" onClick={() => ref.current?.click()}><Paperclip className="h-3.5 w-3.5" />Attach file</button>
              <input ref={ref} type="file" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
              <Button size="sm" type="submit" icon={Send} loading={busy}>Send</Button>
            </div>
          </form>
        )}
      </Card>
    </div>
  )
}

export function PortalProposals() {
  const { toast } = useUI()
  const { data, loading, error, reload } = useFetch('/portal/proposals')
  const [respond, setRespond] = useState(null)
  return (
    <div>
      <PageHeader title="Proposals" description="Review proposals and respond online." />
      {error ? <ErrorState message={error} onRetry={reload} /> : loading ? <SkeletonRows /> : !data.length ? <Card><EmptyState title="No proposals yet" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2">
          {data.map((p) => (
            <Card key={p.id} title={p.title} description={`${p.code} · version ${p.current_version}`} actions={<StatusBadge status={p.status} />}>
              <p className="text-2xl font-semibold">{money(p.current.total_amount, p.current.currency)}</p>
              <p className="text-meta mt-1">Valid until {fmtDate(p.current.valid_until)} · {p.current.delivery_timeline}</p>
              <p className="mt-3 line-clamp-3 text-sm text-slate-600 dark:text-slate-300">{p.current.service_description}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" icon={FileDown} onClick={() => openPdf(`/portal/proposals/${p.id}/pdf`)}>View PDF</Button>
                {p.status === 'sent' && !p.is_expired && <>
                  <Button size="sm" variant="success" onClick={() => setRespond({ p, response: 'accept' })}>Accept</Button>
                  <Button size="sm" variant="secondary" onClick={() => setRespond({ p, response: 'request_revision' })}>Request changes</Button>
                  <Button size="sm" variant="ghost" className="text-danger" onClick={() => setRespond({ p, response: 'reject' })}>Decline</Button></>}
                {p.status === 'sent' && p.is_expired && <Alert tone="red">This proposal has expired. Please contact us for an updated version.</Alert>}
              </div>
            </Card>
          ))}
        </div>
      )}
      <FormModal open={!!respond} onClose={() => setRespond(null)} title={respond?.response === 'accept' ? 'Accept proposal' : respond?.response === 'reject' ? 'Decline proposal' : 'Request changes'}
        submitLabel="Submit" fields={[{ name: 'note', label: respond?.response === 'accept' ? 'Comments (optional)' : 'Please tell us why', type: 'textarea', required: respond?.response !== 'accept' }]}
        onSubmit={async (v) => { await api.post(`/portal/proposals/${respond.p.id}/respond`, { response: respond.response, ...v }); toast('Thank you — your response was recorded.'); setRespond(null); reload() }} />
    </div>
  )
}

export function PortalInvoices() {
  const { data, loading, error, reload } = useFetch('/portal/invoices')
  return (
    <div>
      <PageHeader title="Invoices" description="Download invoices and see what’s outstanding." />
      <Card bodyClass="">
        <DataTable data={data} loading={loading} error={error} onRetry={reload} empty={<EmptyState title="No invoices" />} columns={[
          { key: 'invoice_number', header: 'Invoice' }, { key: 'invoice_date', header: 'Date', render: (r) => fmtDate(r.invoice_date) },
          { key: 'due_date', header: 'Due', render: (r) => fmtDate(r.due_date) }, { key: 'total', header: 'Total', render: (r) => money(r.total, r.currency) },
          { key: 'outstanding', header: 'Outstanding', render: (r) => money(r.outstanding, r.currency) }, { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'pdf', header: '', render: (r) => <Button size="sm" variant="secondary" icon={FileDown} onClick={() => download(`/portal/invoices/${r.id}/pdf`)}>PDF</Button> }]} />
      </Card>
      <p className="text-meta mt-3">To pay, use the bank details on the invoice and include the invoice number as reference. <Link to="/portal/tickets" className="text-primary-600 hover:underline">Need help?</Link></p>
    </div>
  )
}
