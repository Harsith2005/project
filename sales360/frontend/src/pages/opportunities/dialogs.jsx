import { useEffect, useState } from 'react'
import api from '../../services/api'
import { useUI } from '../../contexts/UIContext'
import { FormModal } from '../../components/forms/FormModal'
import { Alert } from '../../components/common/ui'
import { todayISO } from '../../utils/format'

export const STAGES = ['requirement_analysis', 'proposal_preparation', 'proposal_sent', 'negotiation', 'awaiting_acceptance', 'closed_won', 'closed_lost']
export const STAGE_LABEL = {
  requirement_analysis: 'Requirement Analysis', proposal_preparation: 'Proposal Preparation', proposal_sent: 'Proposal Sent',
  negotiation: 'Negotiation', awaiting_acceptance: 'Awaiting Acceptance', closed_won: 'Closed Won', closed_lost: 'Closed Lost',
}
export const LOSS_REASONS = ['price', 'competitor', 'no_budget', 'no_decision', 'timing', 'requirements_mismatch', 'unresponsive', 'other']

export function CloseWonDialog({ opp, open, onClose, onDone }) {
  const { toast } = useUI()
  const [proposals, setProposals] = useState(null)
  useEffect(() => {
    if (open && opp) api.get(`/opportunities/${opp.id}/proposals`).then((r) => setProposals(r.data)).catch(() => setProposals([]))
  }, [open, opp])
  const accepted = (proposals || []).filter((p) => p.status === 'accepted')
  const first = accepted[0]
  return (
    <FormModal open={open && proposals !== null} onClose={onClose} title={`Close won · ${opp?.name || ''}`} submitLabel="Mark as won"
      description="Requires a client-accepted, internally approved proposal. Creates/activates the client, a contract and an onboarding case, and notifies Finance and Onboarding."
      fields={[
        { name: 'proposal_id', label: 'Accepted proposal', type: 'select', required: true, full: true,
          options: accepted.map((p) => ({ value: p.id, label: `${p.code} · v${p.accepted_version} · ${p.current.currency} ${p.current.total_amount}` })) },
        { name: 'final_value', label: 'Final deal value', type: 'money', required: true },
        { name: 'closure_date', label: 'Closure date', type: 'date', required: true },
        { name: 'contract_months', label: 'Contract length (months)', type: 'number', min: 1, max: 120, integer: true, required: true },
        { name: 'contract_start_date', label: 'Contract start date', type: 'date' },
      ]}
      defaultValues={{ proposal_id: first?.id ?? '', final_value: first ? (Number(first.current.total_amount) - Number(first.current.tax_amount)).toFixed(2) : opp?.value, closure_date: todayISO(), contract_months: 12 }}
      onSubmit={async (v) => {
        const { data } = await api.post(`/opportunities/${opp.id}/close-won`, { ...v, proposal_id: Number(v.proposal_id) })
        toast('Deal closed won 🎉 Client, contract and onboarding case created.')
        onDone?.(data.opportunity)
        onClose()
      }}>
      {!accepted.length && <Alert tone="amber">No accepted proposal yet. Send an approved proposal and record the client’s acceptance first.</Alert>}
    </FormModal>
  )
}

export function CloseLostDialog({ opp, open, onClose, onDone }) {
  const { toast } = useUI()
  return (
    <FormModal open={open} onClose={onClose} title={`Close lost · ${opp?.name || ''}`} submitLabel="Mark as lost"
      description="Open follow-ups for this opportunity are cancelled; all history is preserved."
      fields={[
        { name: 'loss_reason', label: 'Loss reason', type: 'select', required: true, options: LOSS_REASONS, full: true },
        { name: 'comments', label: 'Comments', type: 'textarea', required: true },
      ]}
      defaultValues={{ loss_reason: 'price' }}
      onSubmit={async (v) => {
        const { data } = await api.post(`/opportunities/${opp.id}/close-lost`, v)
        toast('Opportunity closed as lost')
        onDone?.(data)
        onClose()
      }} />
  )
}

export function ProposalCreateDialog({ opp, open, onClose, onDone, defaultTax = 18 }) {
  const { toast } = useUI()
  return (
    <FormModal open={open} onClose={onClose} title="New proposal" submitLabel="Create draft" size="max-w-2xl"
      description="Drafts can be edited freely. Once approved, any change creates a new version."
      fields={[
        { name: 'title', label: 'Title', required: true, full: true },
        { name: 'service_description', label: 'Service description', type: 'textarea', required: true, rows: 4 },
        { name: 'quantity', label: 'Quantity', type: 'number', required: true, min: 0.01, step: '0.01' },
        { name: 'unit_price', label: 'Unit price', type: 'money', required: true },
        { name: 'discount', label: 'Discount (amount)', type: 'money' },
        { name: 'tax_rate', label: 'Tax %', type: 'number', min: 0, max: 100, step: '0.01' },
        { name: 'payment_terms', label: 'Payment terms', type: 'textarea', rows: 2 },
        { name: 'delivery_timeline', label: 'Delivery timeline' },
        { name: 'valid_until', label: 'Valid until', type: 'date' },
        { name: 'client_email', label: 'Client email', type: 'email' },
      ]}
      defaultValues={{ title: opp ? `${opp.name} – Proposal` : '', quantity: 1, unit_price: opp?.value || '', discount: 0, tax_rate: defaultTax, payment_terms: '50% advance, 50% on delivery' }}
      onSubmit={async (v) => {
        const { data } = await api.post('/proposals', { ...v, opportunity_id: opp.id, discount: v.discount ?? 0, tax_rate: v.tax_rate ?? 0 })
        toast(`Proposal ${data.code} created`)
        onDone?.(data)
        onClose()
      }} />
  )
}
