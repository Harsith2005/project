import { Navigate, useLocation } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { EmptyState, Spinner } from '../components/common/ui'

export function FullPageLoader() {
  return <div className="flex min-h-screen items-center justify-center text-slate-400"><Spinner className="h-6 w-6" /></div>
}

/** Requires an authenticated employee. Clients are redirected to the portal. */
export function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <FullPageLoader />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (user.role === 'client') return <Navigate to="/portal" replace />
  if (!user.organization) return <Navigate to="/login" replace />
  return children
}

export function ClientRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <FullPageLoader />
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'client') return <Navigate to="/" replace />
  return children
}

/** UI-level guard; the backend enforces the same permissions on every API call. */
export function RequirePerm({ perms, children }) {
  const { can } = useAuth()
  if (!can(...perms)) {
    return <EmptyState icon={ShieldAlert} title="You don’t have access to this page" description="Ask your organization admin if you need access." />
  }
  return children
}

export function PublicOnly({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <FullPageLoader />
  if (user) return <Navigate to={user.role === 'client' ? '/portal' : '/'} replace />
  return children
}
