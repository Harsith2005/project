import { useEffect, useMemo, useState } from 'react'
import { useFieldArray, useForm, useWatch } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Ban, CheckCircle2, Download, FileMinus2, Pencil, Plus, Trash2, Wallet } from 'lucide-react'
import api, { download, errorMessage, fieldErrors } from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Button, Card, Detail, ErrorState, PageHeader, SkeletonRows, StatCard, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { ConfirmDialog } from '../../components/common/Modal'
import { FieldError, FormModal, useLookups } from '../../components/forms/FormModal'
import { History } from '../../components/common/Timeline'
import { addDaysISO, fmtDate, money, todayISO, uid } from '../../utils/format'

const STATUSES = ['draft', 'issued', 'partially_paid', 'paid', 'overdue', 'cancelled']

/* Preview-only arithmetic in integer cents (the backend recalculates with Python Decimal and is authoritative). */
const cents = (v) => Math.round(Number(v || 0) * 100)
export function lineCalc(it) {
  const gross = Math.round(Number(it.quantity || 0) * cents(it.unit_price))
  const disc = cents(it.discount)
  const taxable = gross - disc
  const tax = Math.round((taxable * Number(it.tax_rate || 0)) / 100)
  return { gross, disc, taxable, tax, total: taxable + tax }
}

export function InvoicesList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const { state, update, params } = useListState({ status: new URLSearchParams(window.location.search).get('status') || undefined })
  const { data, loading, error, reload } = useFetch('/invoices', params)
  return (
    <div>
      <PageHeader title="Invoices" description="Draft → approve & issue → payment. Issued invoices are locked; use credit notes for corrections."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Invoices' }]}
        actions={can('invoices.manage') && <Button icon={Plus} onClick={() => navigate('/invoices/new')}>New invoice</Button>} />
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} placeholder="Search number or client…" />
          <FilterSelect value={state.status} onChange={(status) => update({ status })} options={[{ value: 'unpaid', label: 'All unpaid' }, ...STATUSES]} placeholder="All statuses" />
        </Toolbar>
        <DataTable data={data} loading={loading} error={error} onRetry={reload} onRowClick={(r) => navigate(`/invoices/${r.id}`)} sort={state.sort} onSort={(sort) => update({ sort })} columns={[
          { key: 'number', header: 'Invoice', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.invoice_number || 'Draft'}</p><p className="text-meta">{r.code}</p></div> },
          { key: 'client', header: 'Client', render: (r) => r.account.name },
          { key: 'invoice_date', header: 'Date', sortable: true, render: (r) => fmtDate(r.invoice_date) },
          { key: 'due_date', header: 'Due', sortable: true, render: (r) => <span className={r.status === 'overdue' ? 'font-medium text-danger' : ''}>{fmtDate(r.due_date)}</span> },
          { key: 'total', header: 'Total', sortable: true, render: (r) => money(r.total, r.currency) },
          { key: 'outstanding', header: 'Outstanding', sortable: true, render: (r) => money(r.outstanding, r.currency) },
          { key: 'status', header: 'Status', sortable: true, render: (r) => <StatusBadge status={r.status} /> },
        ]} />
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
    </div>
  )
}

export function InvoiceForm() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { toast } = useUI()
  const accounts = useLookups('account')
  const existing = useFetch(id ? `/invoices/${id}` : null, null, { enabled: !!id })
  const [serverError, setServerError] = useState(null)
  const blank = { description: '', quantity: 1, unit_price: '', discount: 0, tax_rate: 18, key: uid() }
  const { register, control, handleSubmit, reset, setError, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { account_id: '', invoice_date: todayISO(), due_date: addDaysISO(30), notes: '', items: [blank] },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'items' })
  const items = useWatch({ control, name: 'items' })
  useEffect(() => {
    const inv = existing.data
    if (inv) reset({ account_id: inv.account.id, invoice_date: inv.invoice_date, due_date: inv.due_date, notes: inv.notes || '',
      items: inv.items.map((it) => ({ ...it, quantity: Number(it.quantity), tax_rate: Number(it.tax_rate), key: uid() })) })
  }, [existing.data, reset])
  const totals = useMemo(() => (items || []).reduce((t, it) => {
    const l = lineCalc(it)
    return { gross: t.gross + l.gross, disc: t.disc + l.disc, tax: t.tax + l.tax, total: t.total + l.total }
  }, { gross: 0, disc: 0, tax: 0, total: 0 }), [items])
  if (existing.data && existing.data.status !== 'draft') return <Alert tone="red">Issued invoices cannot be edited. Use a credit note or cancel instead.</Alert>

  const submit = handleSubmit(async (v) => {
    setServerError(null)
    const payload = { account_id: Number(v.account_id), invoice_date: v.invoice_date, due_date: v.due_date, notes: v.notes || null,
      items: v.items.map(({ description, quantity, unit_price, discount, tax_rate }) => ({ description, quantity, unit_price, discount: discount || 0, tax_rate: tax_rate || 0 })) }
    try {
      const { data } = id ? await api.put(`/invoices/${id}`, payload) : await api.post('/invoices', payload)
      toast(id ? 'Draft updated' : `Draft invoice ${data.code} created`)
      navigate(`/invoices/${data.id}`)
    } catch (e) {
      Object.entries(fieldErrors(e)).forEach(([k, m]) => setError(k, { message: m }))
      setServerError(errorMessage(e))
    }
  })
  const fmt = (c) => (c / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return (
    <form onSubmit={submit} noValidate>
      <PageHeader title={id ? 'Edit draft invoice' : 'New invoice'} breadcrumbs={[{ label: 'Invoices', to: '/invoices' }, { label: id ? 'Edit' : 'New' }]}
        actions={<><Button type="button" variant="secondary" onClick={() => navigate(-1)}>Cancel</Button><Button type="submit" loading={isSubmitting}>Save draft</Button></>} />
      {serverError && <div className="mb-4"><Alert tone="red">{serverError}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Line items" className="lg:col-span-2" bodyClass="">
          <div className="table-wrap">
            <table className="tbl">
              <thead><tr><th className="min-w-[220px]">Description</th><th>Qty</th><th>Unit price</th><th>Discount</th><th>Tax %</th><th className="text-right">Total</th><th /></tr></thead>
              <tbody>
                {fields.map((f, i) => {
                  const e = errors.items?.[i] || {}
                  return (
                    <tr key={f.id}>
                      <td><input className={`input ${e.description ? 'input-error' : ''}`} aria-label="Description" {...register(`items.${i}.description`, { required: 'Required' })} /></td>
                      <td><input type="number" step="0.01" min="0.01" className={`input w-20 ${e.quantity ? 'input-error' : ''}`} aria-label="Quantity" {...register(`items.${i}.quantity`, { required: true, min: 0.01 })} /></td>
                      <td><input type="number" step="0.01" min="0" className={`input w-28 ${e.unit_price ? 'input-error' : ''}`} aria-label="Unit price" {...register(`items.${i}.unit_price`, { required: true, min: 0 })} /></td>
                      <td><input type="number" step="0.01" min="0" className="input w-24" aria-label="Discount" {...register(`items.${i}.discount`, { min: 0, validate: (val, all) => cents(val) <= Math.round(Number(all.items[i].quantity || 0) * cents(all.items[i].unit_price)) || 'Exceeds gross' })} /><FieldError error={e.discount} /></td>
                      <td><input type="number" step="0.01" min="0" max="100" className="input w-20" aria-label="Tax rate" {...register(`items.${i}.tax_rate`, { min: 0, max: 100 })} /></td>
                      <td className="text-right font-medium">{fmt(lineCalc(items?.[i] || {}).total)}</td>
                      <td><button type="button" className="icon-btn h-8 w-8" disabled={fields.length === 1} onClick={() => remove(i)} aria-label="Remove line"><Trash2 className="h-4 w-4" /></button></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="p-3"><Button type="button" size="sm" variant="secondary" icon={Plus} onClick={() => append({ ...blank, key: uid() })}>Add line</Button></div>
        </Card>
        <div className="space-y-4">
          <Card title="Invoice">
            <div className="space-y-3">
              <div><label className="label" htmlFor="account_id">Client *</label>
                <select id="account_id" className={`input ${errors.account_id ? 'input-error' : ''}`} {...register('account_id', { required: 'Client is required' })}>
                  <option value="">— Select client —</option>{accounts.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
                </select><FieldError error={errors.account_id} /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><label className="label" htmlFor="invoice_date">Invoice date</label><input id="invoice_date" type="date" className="input" {...register('invoice_date', { required: true })} /></div>
                <div><label className="label" htmlFor="due_date">Due date</label><input id="due_date" type="date" className="input" {...register('due_date', { required: true })} /></div>
              </div>
              <div><label className="label" htmlFor="notes">Notes</label><textarea id="notes" rows={2} className="input" {...register('notes')} /></div>
            </div>
          </Card>
          <Card title="Totals" description="Preview — final amounts are calculated by the server">
            <dl className="space-y-1.5 text-sm">
              <div className="flex justify-between"><dt className="text-meta">Gross (qty × price)</dt><dd>{fmt(totals.gross)}</dd></div>
              <div className="flex justify-between"><dt className="text-meta">Discount</dt><dd>− {fmt(totals.disc)}</dd></div>
              <div className="flex justify-between"><dt className="text-meta">Tax</dt><dd>{fmt(totals.tax)}</dd></div>
              <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold dark:border-slate-700"><dt>Total</dt><dd>{fmt(totals.total)}</dd></div>
            </dl>
          </Card>
        </div>
      </div>
    </form>
  )
}

export function InvoiceDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can, user } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const { data: inv, loading, error, reload } = useFetch(`/invoices/${id}`)
  const [modal, setModal] = useState(null)
  const [tab, setTab] = useState('items')
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !inv) return <div className="card"><SkeletonRows rows={8} /></div>
  const payable = ['issued', 'partially_paid', 'overdue'].includes(inv.status)
  const ownDraft = inv.created_by_id === user.id && !['org_admin', 'platform_super_admin'].includes(user.role)
  const done = () => { reload(); setModal(null) }
  return (
    <div className="space-y-4">
      <PageHeader title={inv.invoice_number || `Draft ${inv.code}`} description={`${inv.account.name} · ${fmtDate(inv.invoice_date)}`}
        breadcrumbs={[{ label: 'Invoices', to: '/invoices' }, { label: inv.invoice_number || inv.code }]}
        actions={<>
          <Button variant="secondary" icon={Download} onClick={() => download(`/invoices/${id}/pdf`)}>PDF</Button>
          {inv.status === 'draft' && can('invoices.manage') && <>
            <Button variant="ghost" className="text-danger" icon={Trash2} onClick={() => setModal('delete')}>Delete</Button>
            <Button variant="secondary" icon={Pencil} onClick={() => navigate(`/invoices/${id}/edit`)}>Edit</Button></>}
          {inv.status === 'draft' && can('invoices.approve') && <Button variant="success" icon={CheckCircle2} loading={busy} disabled={ownDraft}
            title={ownDraft ? 'Invoices must be approved by someone other than their creator' : undefined}
            onClick={() => run(() => api.post(`/invoices/${id}/approve`), 'Invoice approved and issued').then(reload).catch(() => {})}>Approve & issue</Button>}
          {payable && can('invoices.manage') && <Button variant="secondary" icon={FileMinus2} onClick={() => setModal('credit')}>Credit note</Button>}
          {payable && can('invoices.manage') && Number(inv.amount_paid) === 0 && <Button variant="ghost" className="text-danger" icon={Ban} onClick={() => setModal('cancel')}>Cancel</Button>}
          {payable && can('payments.manage') && <Button icon={Wallet} onClick={() => setModal('pay')}>Record payment</Button>}
        </>} />
      <div className="flex flex-wrap items-center gap-2"><StatusBadge status={inv.status} />{inv.reminder_count > 0 && <span className="text-meta">{inv.reminder_count} reminder(s) sent · last {fmtDate(inv.last_reminder_at)}</span>}</div>
      {inv.status === 'draft' && <Alert tone="amber">Draft — not yet issued. It must be approved before it is sent to the client.</Alert>}
      {inv.status === 'cancelled' && <Alert tone="red">Cancelled: {inv.cancel_reason}</Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total" value={money(inv.total, inv.currency)} />
        <StatCard label="Paid (confirmed)" value={money(inv.amount_paid, inv.currency)} tone="green" />
        <StatCard label="Credited" value={money(inv.amount_credited, inv.currency)} tone="violet" />
        <StatCard label="Outstanding" value={money(inv.outstanding, inv.currency)} tone={Number(inv.outstanding) > 0 ? 'amber' : 'green'} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card bodyClass="" className="lg:col-span-2">
          <Tabs className="px-3 pt-1" value={tab} onChange={setTab} tabs={[{ value: 'items', label: 'Items' }, { value: 'payments', label: 'Payments', count: inv.payments.length }, { value: 'credits', label: 'Credit notes', count: inv.credit_notes.length }, { value: 'history', label: 'History' }]} />
          {tab === 'items' && (
            <>
              <DataTable data={inv.items} columns={[
                { key: 'description', header: 'Description' }, { key: 'quantity', header: 'Qty', render: (r) => Number(r.quantity) },
                { key: 'unit_price', header: 'Unit price', render: (r) => money(r.unit_price, inv.currency) }, { key: 'discount', header: 'Discount', render: (r) => money(r.discount, inv.currency) },
                { key: 'tax', header: 'Tax', render: (r) => `${Number(r.tax_rate)}% · ${money(r.tax_amount, inv.currency)}` },
                { key: 'line_total', header: 'Total', className: 'text-right', render: (r) => <b>{money(r.line_total, inv.currency)}</b> }]} />
              <dl className="ml-auto w-full max-w-xs space-y-1 p-5 text-sm">
                <div className="flex justify-between"><dt className="text-meta">Subtotal</dt><dd>{money(inv.subtotal, inv.currency)}</dd></div>
                <div className="flex justify-between"><dt className="text-meta">Discount</dt><dd>− {money(inv.discount_total, inv.currency)}</dd></div>
                <div className="flex justify-between"><dt className="text-meta">Tax</dt><dd>{money(inv.tax_total, inv.currency)}</dd></div>
                <div className="flex justify-between border-t border-slate-200 pt-2 font-semibold dark:border-slate-700"><dt>Total</dt><dd>{money(inv.total, inv.currency)}</dd></div>
              </dl>
            </>
          )}
          {tab === 'payments' && <DataTable data={inv.payments} columns={[
            { key: 'code', header: 'Payment' }, { key: 'payment_date', header: 'Date', render: (r) => fmtDate(r.payment_date) }, { key: 'method', header: 'Method' },
            { key: 'transaction_reference', header: 'Reference' }, { key: 'amount', header: 'Amount', render: (r) => money(r.amount, inv.currency) }, { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}
          {tab === 'credits' && <DataTable data={inv.credit_notes} columns={[{ key: 'code', header: 'Credit note' }, { key: 'amount', header: 'Amount', render: (r) => money(r.amount, inv.currency) }, { key: 'reason', header: 'Reason' }, { key: 'created_at', header: 'Date', render: (r) => fmtDate(r.created_at) }]} />}
          {tab === 'history' && <History data={inv.history} />}
        </Card>
        <Card title="Billing">
          <dl className="space-y-3"><Detail label="Bill to"><Link className="text-primary-600 hover:underline" to={`/companies/${inv.account.id}`}>{inv.billing_name}</Link></Detail>
            <Detail label="Address"><span className="whitespace-pre-line">{inv.billing_address || '—'}</span></Detail>
            <Detail label="Due date">{fmtDate(inv.due_date)}</Detail><Detail label="Issued">{fmtDate(inv.issued_at)}</Detail><Detail label="Notes">{inv.notes}</Detail></dl>
        </Card>
      </div>
      <FormModal open={modal === 'pay'} onClose={() => setModal(null)} title="Record payment" submitLabel="Record (pending confirmation)"
        description="Payments stay pending until Finance confirms them against the bank statement or provider."
        fields={[{ name: 'amount', label: 'Amount', type: 'money', required: true }, { name: 'method', label: 'Method', type: 'select', required: true, options: ['bank_transfer', 'cash', 'card', 'online', 'other'] },
          { name: 'payment_date', label: 'Payment date', type: 'date', required: true }, { name: 'transaction_reference', label: 'Transaction reference', help: 'Required except for cash' },
          { name: 'notes', label: 'Notes', type: 'textarea' }]}
        defaultValues={{ amount: inv.outstanding, method: 'bank_transfer', payment_date: todayISO(), _key: uid() }}
        onSubmit={async (v) => { await api.post('/payments', { ...v, invoice_id: inv.id, idempotency_key: `${inv.id}-${v.amount}-${v.transaction_reference || ''}-${v.payment_date}` }); toast('Payment recorded — awaiting confirmation'); done() }} />
      <FormModal open={modal === 'credit'} onClose={() => setModal(null)} title="Issue credit note" fields={[{ name: 'amount', label: 'Credit amount', type: 'money', required: true }, { name: 'reason', label: 'Reason', type: 'textarea', required: true }]}
        onSubmit={async (v) => { await api.post(`/invoices/${id}/credit-notes`, v); toast('Credit note issued'); done() }} />
      <ConfirmDialog open={modal === 'cancel'} onClose={() => setModal(null)} title="Cancel invoice" tone="danger" confirmLabel="Cancel invoice" reasonLabel="Cancellation reason" reasonRequired busy={busy}
        message="Only invoices without payments can be cancelled. The record is kept for audit."
        onConfirm={(reason) => run(() => api.post(`/invoices/${id}/cancel`, { reason }), 'Invoice cancelled').then(done)} />
      <ConfirmDialog open={modal === 'delete'} onClose={() => setModal(null)} title="Delete draft?" tone="danger" confirmLabel="Delete" busy={busy}
        onConfirm={() => run(() => api.delete(`/invoices/${id}`), 'Draft deleted').then(() => navigate('/invoices'))} />
    </div>
  )
}
