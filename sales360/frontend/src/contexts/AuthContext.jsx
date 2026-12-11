import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import api, { onSessionExpired, tokens } from '../services/api'
import { setDefaultCurrency } from '../utils/format'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [expired, setExpired] = useState(false)

  const loadMe = useCallback(async () => {
    if (!tokens.access) {
      setUser(null)
      setLoading(false)
      return null
    }
    try {
      const { data } = await api.get('/auth/me')
      setDefaultCurrency(data.organization?.currency)
      setUser(data)
      return data
    } catch {
      setUser(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadMe() }, [loadMe])
  useEffect(() => { setDefaultCurrency(user?.organization?.currency) }, [user])
  useEffect(() => onSessionExpired(() => { setUser(null); setExpired(true) }), [])

  const applySession = (data) => {
    tokens.set(data.access_token, data.refresh_token)
    setDefaultCurrency(data.user?.organization?.currency)
    setUser(data.user)
    setExpired(false)
    return data.user
  }

  const login = async (email, password) => applySession((await api.post('/auth/login', { email, password })).data)
  const register = async (payload) => applySession((await api.post('/auth/register-organization', payload)).data)
  const acceptInvite = async (payload) => applySession((await api.post('/auth/accept-invitation', payload)).data)

  const switchOrg = async (organization_id) => {
    applySession((await api.post('/auth/switch-organization', { organization_id })).data)
    window.location.assign('/')
  }

  const logout = async () => {
    try { await api.post('/auth/logout') } catch { /* token may already be invalid */ }
    tokens.clear()
    setUser(null)
  }

  const value = useMemo(() => ({
    user, loading, expired, login, logout, register, acceptInvite, switchOrg, setUser, reload: loadMe,
    can: (...perms) => !!user && perms.some((p) => user.permissions.includes(p)),
    canAll: (...perms) => !!user && perms.every((p) => user.permissions.includes(p)),
    isClient: user?.role === 'client',
  }), [user, loading, expired, loadMe])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
