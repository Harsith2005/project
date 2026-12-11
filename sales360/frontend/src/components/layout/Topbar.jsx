import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Bell, Building2, Check, ChevronDown, CircleHelp, LogOut, Menu, Moon, Plus, Search, Settings, Sun,
} from 'lucide-react'
import api from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { useDebounce } from '../../hooks/useApi'
import { Avatar, Badge, Spinner } from '../common/ui'
import { timeAgo } from '../../utils/format'
import { ENTITY_ROUTES } from './nav'

function useClickOutside(ref, onOut) {
  useEffect(() => {
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) onOut() }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [ref, onOut])
}

function Popover({ button, children, align = 'right', width = 'w-72' }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useClickOutside(ref, () => setOpen(false))
  return (
    <div className="relative" ref={ref} onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      {button({ open, toggle: () => setOpen((o) => !o) })}
      {open && (
        <div className={`card absolute top-11 z-40 ${width} animate-fade-in overflow-hidden shadow-pop ${align === 'right' ? 'right-0' : 'left-0'}`}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

function GlobalSearch() {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const ref = useRef(null)
  const inputRef = useRef(null)
  const term = useDebounce(q, 250)
  const navigate = useNavigate()
  useClickOutside(ref, () => setOpen(false))

  useEffect(() => {
    const onKey = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); inputRef.current?.focus() } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (term.trim().length < 2) { setResults([]); return }
    let alive = true
    setLoading(true)
    api.get('/search', { params: { q: term.trim() } })
      .then((r) => { if (alive) { setResults(r.data); setActive(0) } })
      .catch(() => alive && setResults([]))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [term])

  const go = (r) => { setOpen(false); setQ(''); navigate(r.url) }
  return (
    <div ref={ref} className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input ref={inputRef} value={q} onFocus={() => setOpen(true)} onChange={(e) => { setQ(e.target.value); setOpen(true) }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)) }
          if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
          if (e.key === 'Enter' && results[active]) go(results[active])
          if (e.key === 'Escape') setOpen(false)
        }}
        className="input h-9 border-transparent bg-slate-100 pl-9 pr-14 focus:bg-white dark:bg-slate-800 dark:focus:bg-slate-900"
        placeholder="Search leads, clients, tickets…" aria-label="Global search" role="combobox" aria-expanded={open} />
      <span className="kbd pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 sm:inline">Ctrl K</span>
      {open && term.trim().length >= 2 && (
        <div className="card absolute left-0 right-0 top-11 z-40 max-h-96 overflow-y-auto p-1 shadow-pop" role="listbox">
          {loading && <div className="flex items-center gap-2 p-3 text-sm text-slate-500"><Spinner /> Searching…</div>}
          {!loading && !results.length && <p className="p-3 text-sm text-slate-500">No matches for “{term}”.</p>}
          {results.map((r, i) => (
            <button key={`${r.type}-${r.id}`} onMouseEnter={() => setActive(i)} onClick={() => go(r)} role="option" aria-selected={i === active}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left ${i === active ? 'bg-slate-100 dark:bg-slate-800' : ''}`}>
              <Badge tone="indigo" className="w-24 justify-center capitalize">{r.type}</Badge>
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium text-slate-800 dark:text-slate-100">{r.title}</span>
                <span className="block truncate text-xs text-slate-500">{r.subtitle}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Notifications() {
  const [data, setData] = useState({ items: [], unread: 0 })
  const navigate = useNavigate()
  const load = () => api.get('/notifications', { params: { page_size: 8 } }).then((r) => setData(r.data)).catch(() => {})
  useEffect(() => {
    load()
    const t = setInterval(load, 60000)
    return () => clearInterval(t)
  }, [])
  const open = async (n, close) => {
    if (!n.is_read) await api.post(`/notifications/${n.id}/read`).catch(() => {})
    close()
    load()
    const fn = ENTITY_ROUTES[n.entity_type]
    if (fn && n.entity_id) navigate(fn(n.entity_id))
  }
  return (
    <Popover width="w-80 sm:w-96" button={({ toggle }) => (
      <button className="icon-btn relative" onClick={() => { toggle(); load() }} aria-label={`Notifications (${data.unread} unread)`}>
        <Bell className="h-[18px] w-[18px]" />
        {data.unread > 0 && <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-semibold text-white">{data.unread > 9 ? '9+' : data.unread}</span>}
      </button>
    )}>
      {(close) => (
        <>
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5 dark:border-slate-800">
            <p className="h-section">Notifications</p>
            <button className="text-xs font-medium text-primary-600 hover:underline" onClick={() => api.post('/notifications/read-all').then(load)}>Mark all read</button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {!data.items.length && <p className="p-6 text-center text-sm text-slate-500">You’re all caught up.</p>}
            {data.items.map((n) => (
              <button key={n.id} onClick={() => open(n, close)} className="flex w-full gap-3 border-b border-slate-50 px-4 py-3 text-left hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50">
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? 'bg-transparent' : 'bg-primary-600'}`} />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium text-slate-800 dark:text-slate-100">{n.title}</span>
                  <span className="line-clamp-2 block text-xs text-slate-500">{n.message}</span>
                  <span className="mt-0.5 block text-[11px] text-slate-400">{timeAgo(n.created_at)}</span>
                </span>
              </button>
            ))}
          </div>
          <Link to="/notifications" onClick={close} className="block px-4 py-2.5 text-center text-xs font-medium text-primary-600 hover:bg-slate-50 dark:hover:bg-slate-800">View all notifications</Link>
        </>
      )}
    </Popover>
  )
}

const QUICK = [
  { label: 'New lead', to: '/leads?new=1', perm: 'leads.create' },
  { label: 'New follow-up', to: '/follow-ups?new=1', perm: 'tasks.manage' },
  { label: 'New opportunity', to: '/opportunities?new=1', perm: 'opps.manage' },
  { label: 'New client', to: '/companies?new=1', perm: 'clients.manage' },
  { label: 'New support ticket', to: '/support?new=1', perm: 'tickets.manage' },
  { label: 'New invoice', to: '/invoices/new', perm: 'invoices.manage' },
  { label: 'Log communication', to: '/communication?new=1', perm: 'comms.create' },
]

export default function Topbar({ onMenu }) {
  const { user, logout, switchOrg, can } = useAuth()
  const { theme, toggleTheme } = useUI()
  const navigate = useNavigate()
  const quick = QUICK.filter((q) => can(q.perm))
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-slate-200/70 bg-white/85 px-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/85 sm:px-5">
      <button className="icon-btn lg:hidden" onClick={onMenu} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
      <GlobalSearch />
      <div className="ml-auto flex items-center gap-1">
        {quick.length > 0 && (
          <Popover width="w-56" button={({ toggle }) => (
            <button className="btn-primary h-9 px-2.5 sm:px-3" onClick={toggle} aria-label="Quick create"><Plus className="h-4 w-4" /><span className="hidden sm:inline">Create</span></button>
          )}>
            {(close) => (
              <div className="p-1">
                {quick.map((q) => (
                  <button key={q.to} onClick={() => { close(); navigate(q.to) }} className="w-full rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800">{q.label}</button>
                ))}
              </div>
            )}
          </Popover>
        )}
        <Notifications />
        <a className="icon-btn hidden sm:inline-flex" href="/api/docs" target="_blank" rel="noreferrer" title="Help & API documentation" aria-label="Help"><CircleHelp className="h-[18px] w-[18px]" /></a>
        <button className="icon-btn" onClick={toggleTheme} aria-label="Toggle dark mode">{theme === 'dark' ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}</button>
        <Popover width="w-72" button={({ toggle }) => (
          <button onClick={toggle} className="ml-1 flex items-center gap-2 rounded-lg p-1 pr-2 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Account menu">
            <Avatar name={user?.full_name} />
            <span className="hidden text-left md:block">
              <span className="block max-w-[140px] truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{user?.full_name}</span>
              <span className="block max-w-[140px] truncate text-[11px] text-slate-500">{user?.organization?.name}</span>
            </span>
            <ChevronDown className="hidden h-3.5 w-3.5 text-slate-400 md:block" />
          </button>
        )}>
          {(close) => (
            <div>
              <div className="border-b border-slate-100 px-4 py-3 dark:border-slate-800">
                <p className="truncate text-sm font-semibold">{user?.full_name}</p>
                <p className="truncate text-xs text-slate-500">{user?.email}</p>
                <Badge tone="violet" className="mt-2">{user?.role_label}</Badge>
              </div>
              {user?.memberships?.length > 0 && (
                <div className="border-b border-slate-100 p-1 dark:border-slate-800">
                  <p className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">Organizations</p>
                  {user.memberships.map((m) => (
                    <button key={m.organization.id} onClick={() => { close(); if (m.organization.id !== user.organization?.id) switchOrg(m.organization.id) }}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-100 dark:hover:bg-slate-800">
                      <Building2 className="h-4 w-4 text-slate-400" />
                      <span className="min-w-0 flex-1"><span className="block truncate">{m.organization.name}</span><span className="block text-[11px] text-slate-500">{m.role_label}</span></span>
                      {m.organization.id === user.organization?.id && <Check className="h-4 w-4 text-primary-600" />}
                    </button>
                  ))}
                </div>
              )}
              <div className="p-1">
                <button onClick={() => { close(); navigate('/settings') }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800"><Settings className="h-4 w-4" /> Profile & settings</button>
                <button onClick={async () => { close(); await logout(); navigate('/login') }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-danger hover:bg-red-50 dark:hover:bg-red-500/10"><LogOut className="h-4 w-4" /> Sign out</button>
              </div>
            </div>
          )}
        </Popover>
      </div>
    </header>
  )
}
