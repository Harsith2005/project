import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck } from 'lucide-react'
import api from '../../services/api'
import { useFetch } from '../../hooks/useApi'
import { Button, Card, EmptyState, ErrorState, PageHeader, SkeletonRows, Tabs } from '../../components/common/ui'
import { Pagination } from '../../components/common/DataTable'
import { ENTITY_ROUTES } from '../../components/layout/nav'
import { fmtDateTime, timeAgo } from '../../utils/format'

export default function Notifications() {
  const navigate = useNavigate()
  const [tab, setTab] = useState('all')
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useFetch('/notifications', { page, page_size: 25, unread_only: tab === 'unread' })
  const toggle = async (n) => { await api.post(`/notifications/${n.id}/read`, null, { params: { read: !n.is_read } }); reload() }
  return (
    <div>
      <PageHeader title="Notifications" description={data ? `${data.unread} unread` : ''} breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Notifications' }]}
        actions={<Button variant="secondary" icon={CheckCheck} onClick={() => api.post('/notifications/read-all').then(reload)}>Mark all as read</Button>} />
      <Tabs className="mb-4" value={tab} onChange={(t) => { setTab(t); setPage(1) }} tabs={[{ value: 'all', label: 'All' }, { value: 'unread', label: 'Unread', count: data?.unread }]} />
      <Card bodyClass="">
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <SkeletonRows /> : !data.items.length ? <EmptyState icon={Bell} title="No notifications" /> : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.items.map((n) => {
              const fn = ENTITY_ROUTES[n.entity_type]
              return (
                <li key={n.id} className={`flex items-start gap-3 px-5 py-3.5 ${n.is_read ? '' : 'bg-primary-50/40 dark:bg-primary-500/5'}`}>
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? 'bg-slate-200 dark:bg-slate-700' : 'bg-primary-600'}`} />
                  <button className="min-w-0 flex-1 text-left" onClick={async () => { if (!n.is_read) await toggle(n); if (fn && n.entity_id) navigate(fn(n.entity_id)) }}>
                    <p className="text-sm font-medium">{n.title}</p><p className="text-sm text-slate-600 dark:text-slate-300">{n.message}</p>
                    <p className="text-meta mt-0.5" title={fmtDateTime(n.created_at)}>{timeAgo(n.created_at)}</p>
                  </button>
                  <button className="text-xs text-primary-600 hover:underline" onClick={() => toggle(n)}>{n.is_read ? 'Mark unread' : 'Mark read'}</button>
                </li>
              )
            })}
          </ul>
        )}
        <Pagination data={data} onPage={setPage} />
      </Card>
    </div>
  )
}
