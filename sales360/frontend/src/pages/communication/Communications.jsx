import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { useFetch, useListState } from '../../hooks/useApi'
import { useAuth } from '../../contexts/AuthContext'
import { Alert, Button, Card, ErrorState, PageHeader } from '../../components/common/ui'
import { FilterSelect, Pagination, SearchInput, Toolbar } from '../../components/common/DataTable'
import { FormModal } from '../../components/forms/FormModal'
import { CommunicationModal } from '../../components/forms/shared'
import { Timeline } from '../../components/common/Timeline'

export default function Communications() {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const { state, update, params: q } = useListState()
  const { data, loading, error, reload } = useFetch('/communications', q)
  const provider = useFetch('/communications/provider-status')
  const [pick, setPick] = useState(false)
  const [link, setLink] = useState(null)
  useEffect(() => { if (params.get('new') === '1') { setPick(true); params.delete('new'); setParams(params, { replace: true }) } }, [params, setParams])
  return (
    <div>
      <PageHeader title="Communication" description="Unified history of emails, calls, meetings, client messages and internal notes."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Communication' }]}
        actions={can('comms.create') && <Button icon={Plus} onClick={() => setPick(true)}>Log communication</Button>} />
      {provider.data && !provider.data.email_live && (
        <div className="mb-4"><Alert tone="amber">Development mode: no email provider is configured. Emails are logged with status “not sent” — nothing is delivered until SMTP is configured on the server.</Alert></div>
      )}
      <Card bodyClass="">
        <Toolbar>
          <SearchInput value={state.search} onChange={(search) => update({ search })} placeholder="Search subject or content…" />
          <FilterSelect value={state.channel} onChange={(channel) => update({ channel })} options={['email', 'call', 'meeting', 'client_message', 'note']} placeholder="All channels" />
        </Toolbar>
        {error ? <ErrorState message={error} onRetry={reload} /> : (
          <Timeline loading={loading} items={(data?.items || []).map((c) => ({
            id: c.id, type: c.channel, title: c.subject || c.channel.replace('_', ' '), at: c.occurred_at, internal: c.is_internal,
            status: c.delivery_status, by: c.created_by?.full_name,
            body: <>{c.body}{(c.account_id || c.lead_id) && <span className="mt-1 block"><Link className="text-xs font-medium text-primary-600 hover:underline" to={c.account_id ? `/companies/${c.account_id}` : `/leads/${c.lead_id}`}>{c.account_id ? 'Open client' : 'Open lead'} →</Link></span>}</>,
          }))} />
        )}
        <Pagination data={data} onPage={(page) => update({ page })} />
      </Card>
      <FormModal open={pick} onClose={() => setPick(false)} title="Who is this communication with?" submitLabel="Continue"
        fields={[{ name: 'account_id', label: 'Client', type: 'account', required: true, full: true }]}
        onSubmit={async (v) => { setPick(false); setLink({ account_id: v.account_id }) }} />
      <CommunicationModal open={!!link} link={link || {}} onClose={() => setLink(null)} onSaved={reload} />
    </div>
  )
}
