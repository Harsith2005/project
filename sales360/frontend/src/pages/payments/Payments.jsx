import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Plus, Undo2, XCircle } from 'lucide-react'
import api from '../../services/api'
import { useAction, useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Button, Card, PageHeader, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { ConfirmDialog } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { fmtDate, labelize, money, todayISO } from '../../utils/format'

export default function Payments() {
  const { can, user } = useAuth()
  const { toast } = useUI()
  const { run, busy } = useAction()
  const [tab, setTab] = useState('all')
  const { state, update, params } = useListState()
  const { data, loading, error, reload } = useFetch('/payments', { ...params, ...(tab === 'pending' ? { status: 'pending' } : {}) }, { enabled: tab !== 'refunds' })
  const refunds = useFetch('/payments/refunds', null, { enabled: tab === 'refunds' })
  const unpaid = useFetch('/invoices', { status: 'unpaid', page_size: 200 }, { enabled: can('payments.manage') })
  const provider = useFetch('/settings/integrations')
  const [modal, setModal] = useState(null)
  const [target, setTarget] = useState(null)
  const close = () => { setModal(null); setTarget(null) }

  return (
    <div>
      <PageHeader title="Payments" description="Record, reconcile and confirm payments. Nothing counts as paid until it is confirmed."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Payments' }]}
        actions={can('payments.manage') && <Button icon={Plus} onClick={() => setModal('record')}>Record payment</Button>} />
      {provider.data && !provider.data.payment_live && <div className="mb-4"><Alert tone="indigo">No online payment gateway is configured. Payments are recorded manually and confirmed by Finance after reconciliation.</Alert></div>}
      <Tabs className="mb-4" value={tab} onChange={(t) => { setTab(t); update({}) }} tabs={[{ value: 'all', label: 'All payments' }, { value: 'pending', label: 'Awaiting confirmation' }, { value: 'refunds', label: 'Refunds' }]} />
      {tab === 'refunds' ? (
        <Card bodyClass="">
          <DataTable data={refunds.data} loading={refunds.loading} error={refunds.error} onRetry={refunds.reload} columns={[
            { key: 'code', header: 'Refund' }, { key: 'payment_code', header: 'Payment' }, { key: 'amount', header: 'Amount', render: (r) => money(r.amount) },
            { key: 'reason', header: 'Reason' }, { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            { key: 'created_at', header: 'Requested', render: (r) => fmtDate(r.created_at) },
            { key: 'actions', header: '', render: (r) => r.status === 'requested' && can('refunds.approve') && r.requested_by_id !== user.id && (
              <div className="flex gap-1">
                <Button size="sm" variant="success" loading={busy} onClick={() => run(() => api.post(`/payments/refunds/${r.id}/decision`, { approve: true }), 'Refund approved').then(refunds.reload)}>Approve</Button>
                <Button size="sm" variant="secondary" onClick={() => { setTarget(r); setModal('reject_refund') }}>Reject</Button>
              </div>) },
          ]} />
        </Card>
      ) : (
        <Card bodyClass="">
          <Toolbar>
            <SearchInput value={state.search} onChange={(search) => update({ search })} placeholder="Search code or reference…" />
            {tab === 'all' && <FilterSelect value={state.status} onChange={(status) => update({ status })} options={['pending', 'confirmed', 'failed', 'partially_refunded', 'refunded']} placeholder="All statuses" />}
            <FilterSelect value={state.method} onChange={(method) => update({ method })} options={['bank_transfer', 'cash', 'card', 'online', 'other']} placeholder="All methods" />
          </Toolbar>
          <DataTable data={data} loading={loading} error={error} onRetry={reload} sort={state.sort} onSort={(sort) => update({ sort })} columns={[
            { key: 'code', header: 'Payment', render: (r) => <div><p className="font-medium text-slate-900 dark:text-slate-100">{r.code}</p><p className="text-meta">{r.transaction_reference || labelize(r.method)}</p></div> },
            { key: 'client', header: 'Client', render: (r) => r.account.name },
            { key: 'invoice', header: 'Invoice', render: (r) => <Link className="text-primary-600 hover:underline" to={`/invoices/${r.invoice_id}`}>{r.invoice_number}</Link> },
            { key: 'payment_date', header: 'Date', sortable: true, render: (r) => fmtDate(r.payment_date) },
            { key: 'amount', header: 'Amount', sortable: true, render: (r) => <span>{money(r.amount, r.currency)}{Number(r.refunded_amount) > 0 && <span className="text-meta block">refunded {money(r.refunded_amount, r.currency)}</span>}</span> },
            { key: 'status', header: 'Status', sortable: true, render: (r) => <div><StatusBadge status={r.status} />{r.failure_reason && <p className="text-meta mt-0.5">{r.failure_reason}</p>}</div> },
            { key: 'actions', header: '', render: (r) => can('payments.manage') && (
              <div className="flex gap-1">
                {r.status === 'pending' && <>
                  <Button size="sm" variant="success" icon={CheckCircle2} onClick={() => { setTarget(r); setModal('confirm') }}>Confirm</Button>
                  <Button size="sm" variant="ghost" icon={XCircle} className="text-danger" onClick={() => { setTarget(r); setModal('fail') }}>Failed</Button></>}
                {['confirmed', 'partially_refunded'].includes(r.status) && <Button size="sm" variant="secondary" icon={Undo2} onClick={() => { setTarget(r); setModal('refund') }}>Refund</Button>}
              </div>) },
          ]} />
          <Pagination data={data} onPage={(page) => update({ page })} />
        </Card>
      )}
      <FormModal open={modal === 'record'} onClose={close} title="Record payment" submitLabel="Record (pending confirmation)"
        fields={[{ name: 'invoice_id', label: 'Invoice', type: 'select', required: true, full: true,
          options: (unpaid.data?.items || []).map((i) => ({ value: i.id, label: `${i.invoice_number} · ${i.account.name} · outstanding ${money(i.outstanding, i.currency)}` })) },
          { name: 'amount', label: 'Amount', type: 'money', required: true }, { name: 'method', label: 'Method', type: 'select', required: true, options: ['bank_transfer', 'cash', 'card', 'online', 'other'] },
          { name: 'payment_date', label: 'Payment date', type: 'date', required: true }, { name: 'transaction_reference', label: 'Transaction reference', help: 'Required except for cash; duplicates are rejected' },
          { name: 'notes', label: 'Notes', type: 'textarea' }]}
        defaultValues={{ method: 'bank_transfer', payment_date: todayISO() }}
        onSubmit={async (v) => { await api.post('/payments', { ...v, invoice_id: Number(v.invoice_id), idempotency_key: `${v.invoice_id}-${v.amount}-${v.transaction_reference || ''}-${v.payment_date}` }); toast('Payment recorded — awaiting confirmation'); close(); reload(); unpaid.reload() }} />
      <ConfirmDialog open={modal === 'confirm'} onClose={close} title={`Confirm ${target?.code}?`} confirmLabel="Confirm payment" tone="success" busy={busy}
        message={`Confirm only after the ${money(target?.amount, target?.currency)} has been verified on the bank statement or by the payment provider.`}
        onConfirm={() => run(() => api.post(`/payments/${target.id}/confirm`), 'Payment confirmed and applied to the invoice').then(() => { close(); reload() })} />
      <ConfirmDialog open={modal === 'fail'} onClose={close} title="Mark payment as failed" tone="danger" confirmLabel="Mark failed" reasonLabel="Failure reason" reasonRequired busy={busy}
        onConfirm={(reason) => run(() => api.post(`/payments/${target.id}/fail`, { reason }), 'Payment marked as failed').then(() => { close(); reload() })} />
      <FormModal open={modal === 'refund'} onClose={close} title={`Request refund · ${target?.code || ''}`} submitLabel="Request refund"
        description="Refunds require approval by an admin or management (not the requester)."
        fields={[{ name: 'amount', label: 'Amount', type: 'money', required: true }, { name: 'reason', label: 'Reason', type: 'textarea', required: true }]}
        defaultValues={{ amount: target ? (Number(target.amount) - Number(target.refunded_amount)).toFixed(2) : '' }}
        onSubmit={async (v) => { await api.post(`/payments/${target.id}/refunds`, v); toast('Refund requested'); close(); reload() }} />
      <ConfirmDialog open={modal === 'reject_refund'} onClose={close} title="Reject refund" tone="danger" confirmLabel="Reject" reasonLabel="Reason" reasonRequired busy={busy}
        onConfirm={(note) => run(() => api.post(`/payments/refunds/${target.id}/decision`, { approve: false, note }), 'Refund rejected').then(() => { close(); refunds.reload() })} />
    </div>
  )
}
