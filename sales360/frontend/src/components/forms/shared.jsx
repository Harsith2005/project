import api from '../../services/api'
import { addDaysISO, todayISO } from '../../utils/format'
import { useUI } from '../../contexts/UIContext'
import { useAuth } from '../../contexts/AuthContext'
import { FormModal } from './FormModal'

export const PRIORITIES = ['low', 'medium', 'high', 'urgent']
export const LEAD_SOURCES = ['website', 'referral', 'social_media', 'email', 'campaign', 'manual', 'csv_import']
export const LEAD_STATUSES = ['new', 'assigned', 'attempting_contact', 'qualified', 'nurturing', 'disqualified', 'converted']

/** Create a follow-up linked to a lead / client / opportunity. */
export function TaskModal({ open, onClose, onSaved, link = {} }) {
  const { toast } = useUI()
  const { can } = useAuth()
  const fields = [
    { name: 'title', label: 'Task title', required: true, full: true },
    { name: 'task_type', label: 'Type', type: 'select', required: true, options: ['follow_up', 'call', 'meeting', 'email', 'general'] },
    { name: 'priority', label: 'Priority', type: 'select', required: true, options: PRIORITIES },
    { name: 'due_date', label: 'Follow-up date', type: 'date', required: true, rules: { validate: (v) => v >= todayISO() || 'Date cannot be in the past' } },
    { name: 'due_time', label: 'Follow-up time', type: 'time' },
    ...(can('tasks.assign') ? [{ name: 'assigned_to_id', label: 'Assign to', type: 'user', placeholder: 'Myself', omitEmpty: true }] : []),
    { name: 'description', label: 'Description', type: 'textarea' },
  ]
  return (
    <FormModal open={open} onClose={onClose} title="Schedule follow-up" fields={fields}
      defaultValues={{ task_type: 'follow_up', priority: 'medium', due_date: addDaysISO(1) }}
      onSubmit={async (v) => {
        const { data } = await api.post('/tasks', { ...v, ...link })
        toast('Follow-up scheduled')
        onSaved?.(data)
        onClose()
      }} />
  )
}

/** Log a call/meeting/email/note against a lead or client. Email can be actually sent via the provider. */
export function CommunicationModal({ open, onClose, onSaved, link = {}, defaultRecipient }) {
  const { toast } = useUI()
  const { can } = useAuth()
  const channels = [
    { value: 'call', label: 'Phone call' }, { value: 'meeting', label: 'Meeting' }, { value: 'email', label: 'Email' },
    { value: 'client_message', label: 'Client message' },
    ...(can('comms.internal') ? [{ value: 'note', label: 'Internal note (never visible to clients)' }] : []),
  ]
  const fields = [
    { name: 'channel', label: 'Channel', type: 'select', required: true, options: channels },
    { name: 'direction', label: 'Direction', type: 'select', required: true, options: ['outbound', 'inbound'] },
    { name: 'subject', label: 'Subject', full: true },
    { name: 'recipient', label: 'Recipient / participant', placeholder: 'name or email' },
    { name: 'occurred_at', label: 'When', type: 'datetime-local' },
    { name: 'body', label: 'Message or summary', type: 'textarea', required: true, rows: 5 },
    { name: 'send_email', label: 'Send this email through the configured email provider (otherwise it is only logged)', type: 'checkbox' },
  ]
  return (
    <FormModal open={open} onClose={onClose} title="Log communication" fields={fields}
      defaultValues={{ channel: 'call', direction: 'outbound', recipient: defaultRecipient || '' }}
      onSubmit={async (v) => {
        const payload = { ...v, ...link, occurred_at: v.occurred_at ? new Date(v.occurred_at).toISOString() : null }
        const { data } = await api.post('/communications', payload)
        if (payload.send_email) {
          toast(data.delivery_status === 'sent' ? 'Email sent.' : `Email not sent: ${data.delivery_detail}`, data.delivery_status === 'sent' ? 'success' : 'warning', 8000)
        } else toast('Communication logged')
        onSaved?.(data)
        onClose()
      }} />
  )
}
