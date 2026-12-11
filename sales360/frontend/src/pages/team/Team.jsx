import { useState } from 'react'
import { MailPlus, UserPlus } from 'lucide-react'
import api from '../../services/api'
import { useFetch } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { Alert, Avatar, Badge, Button, Card, Detail, PageHeader, StatusBadge, Tabs } from '../../components/common/ui'
import { DataTable, FilterSelect, SearchInput, Toolbar } from '../../components/common/DataTable'
import { Modal } from '../../components/common/Modal'
import { FormModal } from '../../components/forms/FormModal'
import { fmtDate, timeAgo } from '../../utils/format'

function MemberPanel({ member, roles, onClose, onChanged }) {
  const { can, user } = useAuth()
  const { toast } = useUI()
  const detail = useFetch(`/users/${member.user_id}`)
  const activity = useFetch(`/users/${member.user_id}/activity`)
  const [mode, setMode] = useState(null)
  const m = detail.data || member
  const pending = detail.data?.pending_work
  const roleOptions = roles.filter((r) => r.key !== 'client').map((r) => ({ value: r.key, label: r.label }))
  return (
    <Modal open onClose={onClose} title={m.full_name} description={`${m.email} · ${m.role_label}`} size="max-w-2xl">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2"><StatusBadge status={m.is_active ? 'active' : 'inactive'} />{m.department && <Badge>{m.department}</Badge>}</div>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Detail label="Job title">{m.job_title}</Detail><Detail label="Phone">{m.phone}</Detail><Detail label="Reporting manager">{m.reporting_manager?.full_name}</Detail>
          <Detail label="Joined">{fmtDate(m.joined_at)}</Detail><Detail label="Last login">{m.last_login_at ? timeAgo(m.last_login_at) : 'Never'}</Detail>
        </dl>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
          {Object.entries(pending || m.workload).filter(([k]) => k !== 'total').map(([k, v]) => (
            <div key={k} className="rounded-lg bg-slate-50 p-2 text-center dark:bg-slate-800/60"><p className="text-lg font-semibold">{v}</p><p className="text-[10px] uppercase text-slate-500">{k.replace(/_/g, ' ')}</p></div>
          ))}
        </div>
        {can('users.manage') && (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => setMode('edit')}>Edit role & details</Button>
            {m.is_active && m.user_id !== user.id && <Button size="sm" variant="ghost" className="text-danger" onClick={() => setMode('deactivate')}>Deactivate</Button>}
            {!m.is_active && <Button size="sm" variant="secondary" onClick={() => api.post(`/users/${m.user_id}/activate`).then(() => { toast('Member re-activated'); onChanged(); detail.reload() })}>Re-activate</Button>}
          </div>
        )}
        <div className="card"><p className="h-section px-4 pt-3">Recent activity</p>
          <ul className="max-h-60 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
            {(activity.data || []).map((a) => <li key={a.id} className="px-4 py-2 text-sm">{a.summary}<span className="text-meta block">{timeAgo(a.created_at)}</span></li>)}
            {activity.data && !activity.data.length && <li className="text-meta px-4 py-3">No activity recorded.</li>}
          </ul>
        </div>
      </div>
      <FormModal open={mode === 'edit'} onClose={() => setMode(null)} title="Edit team member" fields={[
        { name: 'role', label: 'Role', type: 'select', required: true, options: roleOptions }, { name: 'department', label: 'Department' },
        { name: 'job_title', label: 'Job title' }, { name: 'phone', label: 'Phone' },
        { name: 'reporting_manager_id', label: 'Reporting manager', type: 'user', full: true }]}
        defaultValues={{ role: m.role, department: m.department || '', job_title: m.job_title || '', phone: m.phone || '', reporting_manager_id: m.reporting_manager?.id ?? '' }}
        onSubmit={async (v) => { await api.patch(`/users/${m.user_id}`, v); toast('Member updated'); setMode(null); detail.reload(); onChanged() }} />
      <FormModal open={mode === 'deactivate'} onClose={() => setMode(null)} title={`Deactivate ${m.full_name}`} submitLabel="Deactivate"
        description="Inactive employees cannot sign in or receive new work. Their open leads, tasks, opportunities, tickets, work items, onboarding activities and managed clients are transferred."
        fields={[{ name: 'transfer_to_user_id', label: 'Transfer pending work to', type: 'user', full: true, required: (pending?.total || 0) > 0 }, { name: 'reason', label: 'Reason', type: 'textarea' }]}
        onSubmit={async (v) => { const { data } = await api.post(`/users/${m.user_id}/deactivate`, v); toast(`Deactivated. Transferred: ${Object.entries(data.transferred).filter(([, n]) => n).map(([k, n]) => `${n} ${k.replace('_', ' ')}`).join(', ') || 'nothing'}`); setMode(null); onChanged(); onClose() }}>
        {pending?.total > 0 && <Alert tone="amber">{pending.total} pending item(s) will be transferred.</Alert>}
      </FormModal>
    </Modal>
  )
}

export default function Team() {
  const { can } = useAuth()
  const { toast } = useUI()
  const [filters, setFilters] = useState({ search: '', role: undefined, active: undefined })
  const { data, loading, error, reload } = useFetch('/users', Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== '' && v !== undefined)))
  const roles = useFetch('/users/roles')
  const invites = useFetch('/users/invitations', null, { enabled: can('users.manage') })
  const [tab, setTab] = useState('members')
  const [modal, setModal] = useState(null)
  const [current, setCurrent] = useState(null)
  const roleOptions = (roles.data || []).map((r) => ({ value: r.key, label: r.label }))
  return (
    <div>
      <PageHeader title="Team management" description="Employees, roles, reporting lines and workload." breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Team' }]}
        actions={can('users.manage') && <>
          <Button variant="secondary" icon={MailPlus} onClick={() => setModal('invite')}>Invite</Button>
          <Button icon={UserPlus} onClick={() => setModal('add')}>Add member</Button></>} />
      <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[{ value: 'members', label: 'Members', count: data?.length }, ...(can('users.manage') ? [{ value: 'invites', label: 'Pending invitations', count: invites.data?.length }] : []), { value: 'roles', label: 'Roles & permissions' }]} />
      {tab === 'members' && (
        <Card bodyClass="">
          <Toolbar>
            <SearchInput value={filters.search} onChange={(search) => setFilters({ ...filters, search })} />
            <FilterSelect value={filters.role} onChange={(role) => setFilters({ ...filters, role })} options={roleOptions} placeholder="All roles" />
            <FilterSelect value={filters.active} onChange={(active) => setFilters({ ...filters, active })} options={[{ value: 'true', label: 'Active' }, { value: 'false', label: 'Inactive' }]} placeholder="Any status" />
          </Toolbar>
          <DataTable data={data} loading={loading} error={error} onRetry={reload} rowKey="user_id" onRowClick={setCurrent} columns={[
            { key: 'name', header: 'Member', render: (r) => <div className="flex items-center gap-3"><Avatar name={r.full_name} /><div><p className="font-medium text-slate-900 dark:text-slate-100">{r.full_name}</p><p className="text-meta">{r.email}</p></div></div> },
            { key: 'role', header: 'Role', render: (r) => <Badge tone={r.role === 'client' ? 'gray' : 'violet'}>{r.role_label}</Badge> },
            { key: 'department', header: 'Department' },
            { key: 'manager', header: 'Reports to', render: (r) => r.reporting_manager?.full_name || '—' },
            { key: 'workload', header: 'Open workload', render: (r) => <span title={`${r.workload.leads} leads · ${r.workload.tasks} tasks · ${r.workload.opportunities} deals · ${r.workload.tickets} tickets · ${r.workload.work_items} work items`}>{r.workload.total}</span> },
            { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.is_active ? 'active' : 'inactive'} /> },
          ]} />
        </Card>
      )}
      {tab === 'invites' && <Card bodyClass=""><DataTable data={invites.data} loading={invites.loading} columns={[{ key: 'email', header: 'Email' }, { key: 'role_label', header: 'Role' }, { key: 'expires_at', header: 'Expires', render: (r) => (r.expired ? <Badge tone="red">Expired</Badge> : fmtDate(r.expires_at)) }]} /></Card>}
      {tab === 'roles' && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {(roles.data || []).map((r) => (
            <Card key={r.key} title={r.label} description={`${r.permissions.length} permissions`}>
              <div className="flex flex-wrap gap-1">{r.permissions.map((p) => <span key={p} className="chip font-mono text-[10px]">{p}</span>)}</div>
            </Card>
          ))}
        </div>
      )}
      <FormModal open={modal === 'add'} onClose={() => setModal(null)} title="Add team member" description="Creates the account directly with a temporary password you share with the person."
        fields={[{ name: 'full_name', label: 'Full name', required: true }, { name: 'email', label: 'Email', type: 'email', required: true },
          { name: 'password', label: 'Temporary password', type: 'password', required: true, help: '8+ characters with a letter and a number' },
          { name: 'role', label: 'Role', type: 'select', required: true, options: roleOptions }, { name: 'department', label: 'Department' }, { name: 'job_title', label: 'Job title' },
          { name: 'reporting_manager_id', label: 'Reporting manager', type: 'user' }, { name: 'account_id', label: 'Client account (Client role only)', type: 'account' }]}
        defaultValues={{ role: 'sales_executive' }}
        onSubmit={async (v) => { await api.post('/users', v); toast('Team member added'); setModal(null); reload() }} />
      <FormModal open={modal === 'invite'} onClose={() => setModal(null)} title="Invite by email" submitLabel="Send invitation"
        fields={[{ name: 'email', label: 'Email', type: 'email', required: true, full: true }, { name: 'role', label: 'Role', type: 'select', required: true, options: roleOptions.filter((r) => r.value !== 'client') }, { name: 'department', label: 'Department' }]}
        defaultValues={{ role: 'sales_executive' }}
        onSubmit={async (v) => {
          const { data: inv } = await api.post('/users/invite', v)
          if (inv.delivery_status !== 'sent' && inv.invite_link) {
            await navigator.clipboard?.writeText(inv.invite_link).catch(() => {})
            toast(`Email not sent (${inv.delivery_detail}). Invite link copied to clipboard.`, 'warning', 9000)
          } else toast('Invitation sent')
          setModal(null); invites.reload()
        }} />
      {current && <MemberPanel member={current} roles={roles.data || []} onClose={() => setCurrent(null)} onChanged={reload} />}
    </div>
  )
}
